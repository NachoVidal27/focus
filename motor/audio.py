"""Piezas de audio de Focus: elegir la app, capturarla, cortar en silencios y transcribir.

Las usan el motor (python -m motor, que maneja la app) y el script de prueba en_vivo.py.

Cómo fluye el audio en vivo (cada pieza es una clase):
  Captura (WASAPI por proceso, 48 kHz estéreo)
    -> Conversor (16 kHz mono, lo que espera Whisper)
    -> Cortador (Silero VAD: arma tramos de habla cortados en silencios, de menos de 30 s)
    -> Transcriptor (Whisper con OpenVINO en la Iris Xe)
Escucha junta las tres primeras y además guarda el audio en un WAV.
"""
import functools
import logging
import queue
import time
import wave
from concurrent.futures import ThreadPoolExecutor

import numpy as np

log = logging.getLogger(__name__)

HZ = 16000            # Whisper trabaja con audio mono a 16.000 muestras por segundo
HZ_CAPTURA = 48000    # ProcTap siempre entrega 48 kHz, estéreo, float32


# ---------------------------------------------------------------- elegir la app

WEBVIEW = "msedgewebview2.exe"  # el navegador que Windows les presta a apps como Teams o WhatsApp


def proceso_raiz(proceso):
    """Sube por los procesos "padre" mientras tengan el mismo nombre.

    Chrome, Discord y otras apps reparten el trabajo en muchos procesos hijos, y el audio suele
    salir de uno de ellos. Si capturamos el proceso raíz con su árbol completo, entra todo.
    """
    import psutil

    try:
        while (padre := proceso.parent()) is not None and padre.name().lower() == proceso.name().lower():
            proceso = padre
    except psutil.Error:
        pass
    return proceso


def app_de(raiz):
    """La app que el usuario conoce: si el audio sale de un WebView, la que lo abrió.

    Es solo para el nombre. Se captura el WebView, porque Windows entrega el audio de un proceso y de sus
    hijos directos, pero no el de los nietos: capturando la app llegaría silencio (medido el 2026-12-30).
    """
    if raiz.name().lower() == WEBVIEW and (padre := raiz.parent()) is not None:
        return proceso_raiz(padre)
    return raiz


@functools.cache
def hilo_de_audio():
    """Las sesiones de audio se piden siempre desde el mismo hilo: Windows exige prepararlo antes (COM), y así
    no se cambia la preparación de los hilos que capturan."""
    import comtypes

    return ThreadPoolExecutor(1, "sesiones-audio", initializer=comtypes.CoInitialize)


def apps_con_audio():
    """Apps que tienen una sesión de audio abierta en Windows (lo que se ve en el Mezclador de volumen).

    Devuelve {pid a capturar: (nombre de la app, sonando_ahora)}, sin Focus ni los WebView que quedaron sin su app.
    Una app puede estar más de una vez: WhatsApp, por ejemplo, suena por su proceso y también por un WebView.
    """
    return hilo_de_audio().submit(_apps_con_audio).result()


def _apps_con_audio():
    import psutil
    from pycaw.pycaw import AudioUtilities

    motor = proceso_raiz(psutil.Process())
    focus = {motor.pid, motor.ppid()}  # el motor y la ventana que lo abrió
    apps = {}
    for sesion in AudioUtilities.GetAllSessions():
        if sesion.Process is None:  # "Sonidos del sistema" no tiene proceso
            continue
        try:
            raiz = proceso_raiz(sesion.Process)
            app = app_de(raiz)
            nombre = app.name()
        except psutil.Error:  # se cerró justo ahora
            continue
        if app.pid in focus or nombre.lower() in (WEBVIEW, "focus-motor.exe"):
            continue
        _, sonando = apps.get(raiz.pid, (nombre, False))
        apps[raiz.pid] = (nombre, sonando or sesion.State == 1)  # 1 = sesión activa
    return apps


def _exe(nombre):
    return nombre.lower().removesuffix(".exe") + ".exe"


def buscar_app(nombre):
    """(PID a capturar, nombre) de la app con ese nombre (con o sin .exe), aunque todavía no esté sonando.

    Si tiene audio por más de un proceso, elige el que suena."""
    import psutil

    buscado = _exe(nombre)
    con_audio = [(sonando, pid, n) for pid, (n, sonando) in apps_con_audio().items() if n.lower() == buscado]
    if con_audio:
        _, pid, n = max(con_audio, key=lambda c: c[0])
        return pid, n
    for proceso in psutil.process_iter(["name"]):
        if (proceso.info["name"] or "").lower() == buscado:
            raiz = proceso_raiz(proceso)
            return raiz.pid, raiz.name()
    return None


def donde_suena(nombre, pid):
    """El otro proceso por el que la app está sonando ahora, si el que se captura no suena. Si no hay, None."""
    apps = apps_con_audio()
    if apps.get(pid, (None, False))[1]:
        return None
    return next((p for p, (n, sonando) in apps.items() if sonando and p != pid and n.lower() == _exe(nombre)), None)


# ---------------------------------------------------------------- piezas del flujo

class Captura:
    """Graba solo lo que suena en una app (y sus procesos hijos), con WASAPI "loopback por proceso".

    ProcTap entrega trocitos de ~10 ms desde un hilo propio. Los guardamos en una cola sin límite:
    mientras Whisper trabaja, el audio se acumula en la cola en vez de perderse.

    En pausa (off record) cada trocito se cambia por silencio apenas llega: lo que se diga no toca
    ni la cola, ni el WAV, ni Whisper. Hacerlo acá, y no al leer la cola, evita que la pausa llegue
    tarde cuando Whisper está ocupado.
    """

    def __init__(self, pid):
        from proctap import ProcessAudioCapture

        self.cola = queue.Queue()
        self.en_pausa = False
        self.tap = ProcessAudioCapture(pid, on_data=self._recibir)

    def _recibir(self, pcm, _frames):
        self.cola.put(bytes(len(pcm)) if self.en_pausa else pcm)

    def iniciar(self):
        self.tap.start()

    def leer_todo(self):
        """Devuelve todo el audio recibido desde la última llamada (48 kHz estéreo), o None."""
        partes = []
        while True:
            try:
                partes.append(self.cola.get_nowait())
            except queue.Empty:
                break
        if not partes:
            return None
        return np.frombuffer(b"".join(partes), dtype=np.float32).reshape(-1, 2)

    def cerrar(self):
        self.tap.close()


class Conversor:
    """Pasa de 48 kHz estéreo a 16 kHz mono.

    Mezcla los dos canales y se queda con 1 de cada 3 muestras. Antes aplica un filtro pasabajos
    (si no, los agudos "se doblan" y suenan como ruido). El filtro guarda su estado entre trocitos
    para que no aparezcan saltos en las uniones.
    """

    def __init__(self):
        from scipy.signal import firwin

        self.filtro = firwin(97, 7500, fs=HZ_CAPTURA)
        self.estado = np.zeros(len(self.filtro) - 1)
        self.fase = 0  # cuántas muestras saltear para seguir tomando "1 de cada 3" sin cortes

    def convertir(self, estereo):
        from scipy.signal import lfilter

        mono = estereo.mean(axis=1)
        filtrado, self.estado = lfilter(self.filtro, 1.0, mono, zi=self.estado)
        salida = filtrado[self.fase::3]
        self.fase = (self.fase - len(mono)) % 3
        return salida.astype(np.float32)


class Cortador:
    """Junta el audio y lo entrega en tramos de habla cortados en silencios (decisión 0001).

    Cada medio segundo corre Silero VAD sobre lo pendiente. Un tramo sale cuando:
      - la voz ya terminó y lleva un silencio largo (fin de una idea), o
      - hay al menos MIN_TRAMO_S de voz cerrada (para no esperar demasiado), o
      - se llegó a MAX_TRAMO_S (Whisper mira ventanas de 30 s; pasarse le hace perder texto).
    """

    MAX_TRAMO_S = 28
    MIN_TRAMO_S = 6        # tramos más cortos que esto le dan a Whisper poco contexto
    SILENCIO_CIERRE_S = 0.8  # pausa que cierra una frase
    SILENCIO_LARGO_S = 1.5   # pausa que justifica mandar un tramo corto
    CADA_S = 0.5

    def __init__(self):
        from faster_whisper.vad import VadOptions

        self.opciones = VadOptions(
            max_speech_duration_s=self.MAX_TRAMO_S, min_silence_duration_ms=500, speech_pad_ms=200)
        self.pendiente = np.zeros(0, dtype=np.float32)
        self.inicio = 0          # posición absoluta (en muestras) de pendiente[0]
        self.sin_revisar = 0

    def agregar(self, audio):
        self.pendiente = np.concatenate([self.pendiente, audio])
        self.sin_revisar += len(audio)

    def tramos_listos(self, final=False):
        """Devuelve [(segundo de inicio, segundo de fin, audio)] listos para transcribir."""
        if not final and self.sin_revisar < self.CADA_S * HZ:
            return []
        self.sin_revisar = 0
        from faster_whisper.vad import get_speech_timestamps

        total = len(self.pendiente)
        voz = get_speech_timestamps(self.pendiente, self.opciones)
        if not voz:
            if not final and total > 2 * HZ:  # sin voz: descartar, guardando un poquito por si arranca
                self._descartar(total - HZ // 2)
            return []

        if final:
            cerrados = voz
        else:
            cerrados = [v for v in voz if total - v["end"] >= self.SILENCIO_CIERRE_S * HZ]
            # habla sin pausas: el VAD la parte cada MAX_TRAMO_S, y lo partido ya se puede mandar
            if not cerrados and total - voz[0]["start"] >= self.MAX_TRAMO_S * HZ:
                cerrados = voz[:-1] or [{"start": voz[0]["start"], "end": voz[0]["start"] + self.MAX_TRAMO_S * HZ}]
        if not cerrados:
            return []

        # agrupar frases seguidas en tramos de hasta MAX_TRAMO_S
        grupos = []
        for v in cerrados:
            if grupos and v["end"] - grupos[-1][0] <= self.MAX_TRAMO_S * HZ:
                grupos[-1][1] = v["end"]
            else:
                grupos.append([v["start"], v["end"]])

        if not final:
            silencio = total - grupos[-1][1]
            corto = grupos[-1][1] - grupos[-1][0] < self.MIN_TRAMO_S * HZ
            if corto and silencio < self.SILENCIO_LARGO_S * HZ and len(grupos) == 1:
                return []  # frase corta y la pausa fue breve: esperar a que siga hablando

        listos = [((self.inicio + a) / HZ, (self.inicio + b) / HZ, self.pendiente[a:b]) for a, b in grupos]
        self._descartar(grupos[-1][1])
        return listos

    def _descartar(self, hasta):
        self.pendiente = self.pendiente[hasta:]
        self.inicio += hasta


LETRAS_GLOSARIO = 420  # Whisper mira 224 tokens de texto previo; la app no deja pasarse (base.ts usa el mismo número)


def texto_glosario(terminos):
    """Whisper recibe los términos como "texto previo", como si se acabaran de decir: así reconoce mejor siglas y
    nombres. Si no entran todos quedan los primeros, porque de un texto largo Whisper descarta el principio."""
    elegidos = []
    for t in terminos:
        if len(", ".join([*elegidos, t])) > LETRAS_GLOSARIO:
            break
        elegidos.append(t)
    return f"Glosario: {', '.join(elegidos)}." if elegidos else None


def elegir_dispositivo():
    """Dónde corre Whisper: en los gráficos Intel si hay ("GPU", "GPU.0", "GPU.1"...), y si no en el procesador ("CPU").

    OpenVINO también muestra placas de otras marcas (en la PC de Nacho, la NVIDIA es "GPU.1"), pero está hecho para
    las de Intel. La marca sale del número de fabricante: "GPU: vendor=0x8086 arch=v12.0.0"."""
    import openvino as ov

    core = ov.Core()
    for d in core.available_devices:
        if d.startswith("GPU"):
            try:
                if "vendor=0x8086" in core.get_property(d, "DEVICE_ARCHITECTURE").lower():
                    return d
            except Exception as e:
                log.warning("No pude ver de qué marca es %s, así que no lo uso: %s", d, e)
    return "CPU"


class Transcriptor:
    """Whisper con OpenVINO (decisión 0001): small en vivo y large-v3-turbo al terminar.

    El idioma se le dice siempre (decisión 0007): si tiene que adivinarlo, con frases cortas se equivoca, y
    si se le dice uno distinto del que se habla, traduce mal y se queda repitiendo la misma frase."""

    REPETICIONES = 2  # una frase idéntica a las dos anteriores es Whisper trabado: se descarta

    def __init__(self, carpeta, dispositivo=None, glosario=(), idioma="es"):
        """dispositivo: "GPU.0" o "CPU"; None lo elige solo. glosario: lista de términos de la materia (decisión 0011)."""
        import openvino_genai

        self.dispositivo = dispositivo or elegir_dispositivo()
        t = time.perf_counter()
        self.modelo = openvino_genai.WhisperPipeline(str(carpeta), self.dispositivo)
        self.carga_s = time.perf_counter() - t
        log.info("Whisper corre en %s", "los gráficos Intel" if self.dispositivo.startswith("GPU") else "el procesador")
        self.glosario = texto_glosario(glosario)
        self.idioma = idioma
        self.ultimas = []  # las últimas frases, normalizadas, para detectar repeticiones

    def transcribir(self, audio):
        extra = {"initial_prompt": self.glosario} if self.glosario else {}
        r = self.modelo.generate(audio, language=f"<|{self.idioma}|>", task="transcribe", return_timestamps=True, **extra)
        return self.sin_repetir([(c.start_ts, c.text.strip()) for c in r.chunks if c.text.strip()])

    def sin_repetir(self, frases):
        """Saca la tercera vez seguida (y las siguientes) que aparece la misma frase. Sigue la cuenta entre
        llamadas, porque en vivo cada tramo de audio se transcribe por separado."""
        quedan = []
        for s, texto in frases:
            clave = "".join(ch for ch in texto.lower() if ch.isalnum())
            if clave and self.ultimas.count(clave) == self.REPETICIONES == len(self.ultimas):
                continue
            self.ultimas = [*self.ultimas, clave][-self.REPETICIONES:]
            quedan.append((s, texto))
        return quedan


class Escucha:
    """Captura una app y va entregando tramos de habla listos para Whisper.

    Llamar a paso() seguido (por ejemplo, cada 50 ms). Cada llamada:
      - junta el audio nuevo y lo pasa a 16 kHz mono,
      - si la app no mandó nada, rellena con silencio para que los minutos sigan al reloj,
      - lo guarda en el WAV y lo pasa al Cortador,
      - devuelve los tramos listos para transcribir.
    """

    SILENCIO_AVISO_S = 15

    def __init__(self, pid, ruta_wav):
        self.captura, self.conversor, self.cortador = Captura(pid), Conversor(), Cortador()
        self.wav = wave.open(str(ruta_wav), "wb")
        self.wav.setnchannels(1)
        self.wav.setsampwidth(2)
        self.wav.setframerate(HZ)
        self.recibidas = 0
        self.ultimo_sonido = 0  # posición (en muestras) de lo último que sonó
        self.callada = False    # True mientras la app lleva SILENCIO_AVISO_S sin sonar
        self.t0 = None

    def iniciar(self):
        self.captura.iniciar()
        self.t0 = time.monotonic()

    @property
    def segundos(self):
        return self.recibidas / HZ

    @property
    def silencio_s(self):
        """Cuánto hace que la app no suena (una pausa no cuenta: ese silencio es a propósito)."""
        return (self.recibidas - self.ultimo_sonido) / HZ

    def seguir(self):
        """El usuario avisó que la clase sigue: el silencio vuelve a contar desde cero."""
        self.ultimo_sonido = self.recibidas

    def pausar(self, si):
        """Pausa o reanuda, y devuelve el segundo de la clase en que pasó."""
        self.captura.en_pausa = si
        return time.monotonic() - self.t0

    def paso(self):
        estereo = self.captura.leer_todo()
        audio = self.conversor.convertir(estereo) if estereo is not None else np.zeros(0, np.float32)
        faltan = int((time.monotonic() - self.t0) * HZ) - self.recibidas - len(audio)
        if faltan > HZ // 4:
            audio = np.concatenate([audio, np.zeros(faltan, np.float32)])
        if len(audio):
            self._sumar(audio)
            if self.captura.en_pausa or np.abs(audio).max() >= 1e-4:  # el silencio de una pausa es a propósito
                self.ultimo_sonido = self.recibidas
        self.callada = self.silencio_s > self.SILENCIO_AVISO_S
        return self.cortador.tramos_listos()

    def _sumar(self, audio):
        self.recibidas += len(audio)
        self.wav.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
        self.cortador.agregar(audio)

    def app_cerrada(self):
        """La app se cerró: suelta la captura y devuelve lo pendiente. No llamar a paso() hasta reconectar()."""
        tramos = self.paso()
        self._cerrar_captura()
        self.callada = False
        return tramos + self.cortador.tramos_listos(final=True)

    def reconectar(self, pid):
        """La app volvió, con otro proceso. Lo que duró el corte queda como silencio."""
        nueva = Captura(pid)
        nueva.en_pausa = self.captura.en_pausa  # si estaba en pausa, sigue en pausa
        nueva.iniciar()
        self.captura = nueva
        self._sumar(np.zeros(max(0, int((time.monotonic() - self.t0) * HZ) - self.recibidas), np.float32))
        self.ultimo_sonido = self.recibidas  # el corte no cuenta como "sin audio"

    def cambiar_a(self, pid):
        """La app sigue abierta, pero suena por otro proceso. El silencio se sigue contando desde lo último que sonó."""
        ultimo = self.ultimo_sonido
        self._cerrar_captura()
        self.reconectar(pid)
        self.ultimo_sonido = ultimo

    def _cerrar_captura(self):
        try:
            self.captura.cerrar()
        except Exception:  # la app ya no existe: no hay nada más que soltar
            log.exception("No pude cerrar la captura")

    def terminar(self):
        """Corta la captura, cierra el WAV y devuelve lo que quedaba pendiente."""
        self._cerrar_captura()
        self.wav.close()
        return self.cortador.tramos_listos(final=True)


# ---------------------------------------------------------------- pasada post-clase

def leer_wav(ruta):
    """Lee un WAV de 16 kHz mono. Si quedó sin cerrar (la app se cerró de golpe), lee lo que haya igual."""
    with wave.open(str(ruta), "rb") as w:
        datos = w.readframes(w.getnframes())
    if not datos:  # cabecera sin actualizar: el audio está ahí, después de los 44 bytes de cabecera
        datos = ruta.read_bytes()[44:]
        datos = datos[: len(datos) // 2 * 2]
    return np.frombuffer(datos, dtype=np.int16).astype(np.float32) / 32768


def cortar_en_silencios(audio, maximo_s=28):
    """Divide una grabación completa en tramos de habla de menos de 30 s (decisión 0001)."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opciones = VadOptions(max_speech_duration_s=maximo_s, min_silence_duration_ms=500, speech_pad_ms=200)
    tramos = []
    for h in get_speech_timestamps(audio, opciones):
        if tramos and h["end"] - tramos[-1][0] <= maximo_s * HZ:
            tramos[-1][1] = h["end"]
        else:
            tramos.append([h["start"], h["end"]])
    return [(inicio / HZ, audio[inicio:fin]) for inicio, fin in tramos]

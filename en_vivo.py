"""Transcripción en vivo del audio de una app (Zoom por defecto). Todo corre en esta PC.

  uv run en_vivo.py apps                      -> lista las apps que tienen audio abierto
  uv run en_vivo.py transcribir               -> captura Zoom y muestra el texto en vivo
  uv run en_vivo.py transcribir --app chrome  -> captura otra app (Chrome entero, Discord, etc.)

Ctrl+C termina. El audio (WAV) y el texto quedan en datos/en_vivo/.

Cómo fluye el audio (cada pieza es una clase de este archivo):
  Captura (WASAPI por proceso, 48 kHz estéreo)
    -> Conversor (16 kHz mono, lo que espera Whisper)
    -> Cortador (Silero VAD: arma tramos de habla cortados en silencios, de menos de 30 s)
    -> Transcriptor (Whisper small con OpenVINO en la Iris Xe)
"""
import argparse
import os
import queue
import sys
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).parent
SALIDA = RAIZ / "datos" / "en_vivo"
MODELOS = RAIZ / "models"
HZ = 16000            # Whisper trabaja con audio mono a 16.000 muestras por segundo
HZ_CAPTURA = 48000    # ProcTap siempre entrega 48 kHz, estéreo, float32


# ---------------------------------------------------------------- elegir la app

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


def apps_con_audio():
    """Apps que tienen una sesión de audio abierta en Windows (lo que se ve en el Mezclador de volumen).

    Devuelve {pid raíz: (nombre, sonando_ahora)}.
    """
    from pycaw.pycaw import AudioUtilities

    apps = {}
    for sesion in AudioUtilities.GetAllSessions():
        if sesion.Process is None:  # "Sonidos del sistema" no tiene proceso
            continue
        raiz = proceso_raiz(sesion.Process)
        nombre, sonando = apps.get(raiz.pid, (raiz.name(), False))
        apps[raiz.pid] = (nombre, sonando or sesion.State == 1)  # 1 = sesión activa
    return apps


def buscar_app(nombre):
    """PID raíz de la app con ese nombre (con o sin .exe), aunque todavía no esté sonando."""
    import psutil

    buscado = nombre.lower().removesuffix(".exe") + ".exe"
    for proceso in psutil.process_iter(["name"]):
        if (proceso.info["name"] or "").lower() == buscado:
            raiz = proceso_raiz(proceso)
            return raiz.pid, raiz.name()
    return None


def mostrar_apps(apps):
    if not apps:
        print("Ninguna app tiene audio abierto ahora.")
    for i, (pid, (nombre, sonando)) in enumerate(apps.items(), 1):
        print(f"  {i}. {nombre:28} pid {pid:<7} {'sonando' if sonando else 'en silencio'}")


def elegir_app(nombre):
    """Busca la app pedida; si no está abierta, ofrece elegir entre las que tienen audio."""
    encontrada = buscar_app(nombre)
    if encontrada:
        return encontrada
    print(f"No encontré {nombre} abierto. Estas apps tienen audio:")
    apps = apps_con_audio()
    mostrar_apps(apps)
    if not apps:
        raise SystemExit("Abrí la app (o poné algo a sonar) y probá de nuevo.")
    opcion = input("Número de la app a capturar (Enter para salir): ").strip()
    if not opcion.isdigit() or not 1 <= int(opcion) <= len(apps):
        raise SystemExit("Cancelado.")
    pid = list(apps)[int(opcion) - 1]
    return pid, apps[pid][0]


# ---------------------------------------------------------------- piezas del flujo

class Captura:
    """Graba solo lo que suena en una app (y sus procesos hijos), con WASAPI "loopback por proceso".

    ProcTap entrega trocitos de ~10 ms desde un hilo propio. Los guardamos en una cola sin límite:
    mientras Whisper trabaja, el audio se acumula en la cola en vez de perderse.
    """

    def __init__(self, pid):
        from proctap import ProcessAudioCapture

        self.cola = queue.Queue()
        self.tap = ProcessAudioCapture(pid, on_data=lambda pcm, _frames: self.cola.put(pcm))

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


class Transcriptor:
    """Whisper con OpenVINO (decisión 0001): small en vivo, en la Iris Xe ("GPU.0")."""

    def __init__(self, carpeta, dispositivo, glosario=None):
        import openvino_genai

        t = time.perf_counter()
        self.modelo = openvino_genai.WhisperPipeline(str(carpeta), dispositivo)
        self.carga_s = time.perf_counter() - t
        # El glosario se le pasa a Whisper como "texto previo": así reconoce mejor siglas y nombres.
        self.glosario = glosario

    def transcribir(self, audio):
        extra = {"initial_prompt": self.glosario} if self.glosario else {}
        r = self.modelo.generate(audio, language="<|es|>", task="transcribe", return_timestamps=True, **extra)
        return [(c.start_ts, c.text.strip()) for c in r.chunks if c.text.strip()]


# ---------------------------------------------------------------- programa

def minuto(segundos):
    return f"{int(segundos // 3600):d}:{int(segundos // 60 % 60):02d}:{int(segundos % 60):02d}"


def transcribir(a):
    import psutil

    if a.pid:
        import psutil
        pid, nombre = a.pid, psutil.Process(a.pid).name()
    else:
        pid, nombre = elegir_app(a.app)
    print(f"Cargando Whisper {a.modelo} en {a.dispositivo}...", flush=True)
    glosario = a.glosario.read_text(encoding="utf-8").strip() if a.glosario else None
    transcriptor = Transcriptor(MODELOS / f"openvino-{a.modelo}-int8", a.dispositivo, glosario)
    print(f"Modelo listo en {transcriptor.carga_s:.1f} s.")

    SALIDA.mkdir(parents=True, exist_ok=True)
    base = SALIDA / f"{datetime.now():%Y-%m-%d_%H%M}_{nombre.removesuffix('.exe')}"
    wav = wave.open(str(base.with_suffix(".wav")), "wb")
    wav.setnchannels(1)
    wav.setsampwidth(2)
    wav.setframerate(HZ)
    texto = open(base.with_suffix(".txt"), "w", encoding="utf-8")

    captura, conversor, cortador = Captura(pid), Conversor(), Cortador()
    proceso = psutil.Process()
    cpu0 = sum(proceso.cpu_times()[:2])
    latencias, recibidas, aviso_silencio = [], 0, False

    def procesar(tramos):
        for inicio, fin, audio in tramos:
            for s, frase in transcriptor.transcribir(audio):
                linea = f"[{minuto(inicio + s)}] {frase}"
                print(linea, flush=True)
                texto.write(linea + "\n")
            texto.flush()
            # demora entre que se dijo el final del tramo y que aparece el texto
            latencias.append(time.monotonic() - (t0 + fin))

    captura.iniciar()
    t0 = time.monotonic()
    print(f"Capturando {nombre} (pid {pid}). Ctrl+C para terminar.\n", flush=True)
    try:
        while not a.segundos or time.monotonic() - t0 < a.segundos:
            estereo = captura.leer_todo()
            audio = conversor.convertir(estereo) if estereo is not None else np.zeros(0, np.float32)
            # Si la app no manda nada (no está sonando), rellenamos con silencio para que los minutos
            # del texto sigan coincidiendo con el reloj de la clase.
            faltan = int((time.monotonic() - t0) * HZ) - recibidas - len(audio)
            if faltan > HZ // 4:
                audio = np.concatenate([audio, np.zeros(faltan, np.float32)])
            if len(audio):
                recibidas += len(audio)
                wav.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
                cortador.agregar(audio)

            ultimos = cortador.pendiente[-15 * HZ:]
            if recibidas > 15 * HZ and not aviso_silencio and np.abs(ultimos).max(initial=0) < 1e-4:
                print(f"(aviso: hace 15 s que {nombre} no suena. ¿Está en la llamada y con el volumen subido?)")
                aviso_silencio = True
            elif aviso_silencio and np.abs(ultimos[-HZ:]).max(initial=0) >= 1e-4:
                aviso_silencio = False

            procesar(cortador.tramos_listos())
            time.sleep(0.05)
    except KeyboardInterrupt:
        print("\nTerminando: transcribo lo que quedaba...", flush=True)
    finally:
        captura.cerrar()
        procesar(cortador.tramos_listos(final=True))
        duracion = time.monotonic() - t0
        wav.close()
        texto.close()

    cpu = (sum(proceso.cpu_times()[:2]) - cpu0) / duracion / os.cpu_count() * 100
    print(f"\nDuración {minuto(duracion)} | CPU promedio {cpu:.0f}% | RAM {proceso.memory_info().rss // 2**20} MB")
    if latencias:
        print(f"Demora del texto: promedio {np.mean(latencias):.1f} s, máxima {max(latencias):.1f} s "
              f"({len(latencias)} tramos)")
    print(f"Guardado: {base.with_suffix('.wav')} y {base.with_suffix('.txt')}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("apps", help="lista las apps con audio abierto")
    t = sub.add_parser("transcribir", help="captura una app y transcribe en vivo")
    t.add_argument("--app", default="Zoom.exe", help="nombre del programa (Zoom.exe, chrome, Discord...)")
    t.add_argument("--pid", type=int, help="capturar un proceso puntual por su número (para pruebas)")
    t.add_argument("--segundos", type=float, help="terminar solo después de este tiempo")
    t.add_argument("--modelo", default="small", choices=["small", "large-v3-turbo"])
    t.add_argument("--dispositivo", default="GPU.0", help="GPU.0 = Iris Xe, CPU = procesador")
    t.add_argument("--glosario", type=Path, help="archivo de texto con términos de la materia")
    a = p.parse_args()
    if a.cmd == "apps":
        mostrar_apps(apps_con_audio())
    else:
        transcribir(a)


if __name__ == "__main__":
    main()

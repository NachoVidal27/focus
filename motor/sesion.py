"""Una clase de punta a punta, en un hilo aparte para que el motor siga atendiendo órdenes.

  1. Carga Whisper small y captura la app: manda cada frase a la app y la guarda como pasada 'vivo'.
  2. Al recibir "terminar", corta la captura y libera el modelo chico.
  3. Pasada post-clase: transcribe el WAV completo con large-v3-turbo y lo guarda como pasada 'final'.

Si la app se cierra en plena clase, la sesión queda en pausa y sigue sola cuando la app vuelve. Si pasan
ESPERA_APP_S sin que vuelva, da la clase por terminada en el momento en que se cerró. Si la app sigue
abierta pero lleva FIN_SILENCIO_S sin sonar (Zoom en la bandeja, Chrome en segundo plano), también la
termina, avisando AVISO_FIN_S antes para que el usuario pueda decir que sigue (decisión 0005). Los
15 minutos dejan pasar el recreo de 10 de una clase.

Si se crea sin pid, hace solo el paso 3 (para retomar una clase que quedó a medias).

Si el modelo grande todavía no se bajó, la clase queda pendiente con su audio: __main__ la retoma cuando esté.
"""
import gc
import logging
import threading
import time

import psutil

from . import modelos
from .audio import Escucha, Transcriptor, buscar_app, cortar_en_silencios, donde_suena, leer_wav
from .protocolo import emitir

log = logging.getLogger(__name__)


class Sesion(threading.Thread):
    ESPERA_APP_S = 15 * 60
    FIN_SILENCIO_S = 15 * 60
    AVISO_FIN_S = 3 * 60
    MIRAR_APP_CADA_S = 1
    BUSCAR_SONIDO_S = 3  # con este silencio, y cada tanto como esto, mira si la app suena por otro proceso

    def __init__(self, base, clase_id, ruta_audio, modelos, dispositivo, pid=None, app=None, al_terminar=None):
        super().__init__(daemon=True, name=f"clase-{clase_id}")
        self.base, self.clase_id, self.ruta_audio = base, clase_id, ruta_audio
        self.modelos, self.dispositivo = modelos, dispositivo
        self.pid, self.app = pid, app
        self.al_terminar = al_terminar  # a quién avisarle cuando está la transcripción final
        self.parar = threading.Event()
        self.audio_cerrado = threading.Event()  # el WAV ya quedó completo en disco
        self.escucha = None  # existe mientras se graba
        self.pausada = False
        self.app_cerrada = False
        self.pausa_desde = None   # segundo de la clase en que empezó la pausa
        self.cerrada_desde = None  # segundo de la clase en que se cerró la app
        self.termina_en = None     # segundos que faltan para terminarla por silencio, cuando ya se avisó
        self.candado = threading.Lock()  # la pausa la piden las órdenes; el cierre de la app, este hilo

    def _transcriptor(self, modelo):
        """El glosario se lee cada vez: lo que se agregue durante la clase ya sirve para la pasada final."""
        return Transcriptor(self.modelos / modelo, self.dispositivo, self.base.glosario(self.base.materia(self.clase_id)),
                            self.base.idioma(self.clase_id))

    @property
    def grabando(self):
        return self.is_alive() and self.pid is not None and not self.parar.is_set()

    def pausar(self, si):
        """Off record: lo llama el hilo de las órdenes, para que corte ya aunque Whisper esté ocupado."""
        if self.escucha is None or not self.grabando:
            raise RuntimeError("No hay ninguna clase grabándose.")
        with self.candado:
            if self.app_cerrada:
                raise RuntimeError("La app está cerrada: la clase sigue sola cuando vuelva.")
            if si == self.pausada:
                return
            segundo = round(self.escucha.pausar(si), 1)
            self.pausada = si
            self.pausa_desde = segundo if si else None
            if si:
                self.base.abrir_pausa(self.clase_id, segundo)
            else:
                self.base.cerrar_pausa(self.clase_id, segundo)
        emitir("pausa", clase_id=self.clase_id, activa=si, segundo=segundo)

    def seguir(self):
        """Respuesta al aviso de fin por silencio: la clase sigue."""
        if self.escucha is None or not self.grabando:
            raise RuntimeError("No hay ninguna clase grabándose.")
        with self.candado:
            self.escucha.seguir()

    def _mirar_silencio(self, escucha):
        """Avisa que la clase va a terminar por silencio, o que ya no. True si hay que terminarla."""
        with self.candado:
            quieto = escucha.silencio_s
        termina_en = None if quieto < self.FIN_SILENCIO_S - self.AVISO_FIN_S else max(0.0, self.FIN_SILENCIO_S - quieto)
        if (termina_en is None) != (self.termina_en is None):
            emitir("fin_por_silencio", clase_id=self.clase_id,
                   termina_en_s=None if termina_en is None else round(termina_en))
        self.termina_en = termina_en
        if quieto >= self.FIN_SILENCIO_S:
            log.info("%s lleva %d minutos sin sonar: termino la clase", self.app, quieto // 60)
            return True
        return False

    def informe(self):
        """Cómo va la clase, para la app que se recargó en plena clase y perdió la cuenta."""
        if not self.grabando:
            return {"clase_id": self.clase_id, "estado": "procesando"}
        if self.escucha is None:
            return {"clase_id": self.clase_id, "estado": "cargando", "app": self.app}
        with self.candado:
            return {"clase_id": self.clase_id, "estado": "grabando", "app": self.app,
                    "segundo": round(time.monotonic() - self.escucha.t0, 1), "pausa_s": self.pausa_desde,
                    "cerrada_s": self.cerrada_desde, "callada": self.escucha.callada,
                    "termina_en_s": None if self.termina_en is None else round(self.termina_en)}

    def _esperar_app(self, escucha):
        """La app se cerró. Espera a que vuelva; False si hay que terminar la clase."""
        with self.candado:
            self.app_cerrada = True
            segundo = self.cerrada_desde = round(escucha.segundos, 1)
            if not self.pausada:
                self.base.abrir_pausa(self.clase_id, segundo)
        log.info("%s se cerró en el segundo %s", self.app, segundo)
        emitir("app", clase_id=self.clase_id, abierta=False, segundo=segundo)
        limite = time.monotonic() + self.ESPERA_APP_S
        while time.monotonic() < limite and not self.parar.wait(self.MIRAR_APP_CADA_S):
            encontrada = buscar_app(self.app)
            if encontrada is None:
                continue
            try:
                proceso = psutil.Process(encontrada[0])
                escucha.reconectar(proceso.pid)
            except Exception as e:  # recién está abriendo: probar de nuevo en la próxima vuelta
                log.info("Todavía no pude volver a capturar %s: %s", self.app, e)
                continue
            self.pid, self.proceso = proceso.pid, proceso
            with self.candado:
                self.app_cerrada = False
                self.cerrada_desde = None
                segundo = round(time.monotonic() - escucha.t0, 1)
                if not self.pausada:
                    self.base.cerrar_pausa(self.clase_id, segundo)
            log.info("%s volvió (pid %s)", self.app, self.pid)
            emitir("app", clase_id=self.clase_id, abierta=True, segundo=segundo)
            return True
        if not self.pausada:  # la clase termina donde se cerró la app: no hay tramo que mostrar
            self.base.descartar_pausa(self.clase_id)
        return False

    def _seguir_sonido(self, escucha):
        """Teams o WhatsApp pueden empezar a sonar por otro proceso que el que se eligió al iniciar la clase."""
        try:
            pid = donde_suena(self.app, self.pid)
            if pid is None:
                return
            with self.candado:  # una pausa pedida justo ahora tiene que valer también para la captura nueva
                escucha.cambiar_a(pid)
            self.pid, self.proceso = pid, psutil.Process(pid)
            log.info("%s suena por otro proceso (pid %s): sigo desde ahí", self.app, pid)
        except Exception as e:  # se prueba de nuevo en la próxima vuelta
            log.warning("No pude buscar por dónde suena %s: %s", self.app, e)

    def _estado(self, estado, **extra):
        emitir("estado", clase_id=self.clase_id, estado=estado, **extra)

    def run(self):
        try:
            if self.pid is not None:
                self._en_vivo()
            if modelos.completo(self.modelos, modelos.GRANDE):
                self._post_clase()
            else:
                log.info("La clase %s espera a que se baje el modelo grande", self.clase_id)
                emitir("esperando_modelo", clase_id=self.clase_id)
        except Exception as e:
            log.exception("Falló la clase %s", self.clase_id)
            self.base.estado(self.clase_id, "error", error=str(e))
            emitir("error", clase_id=self.clase_id, mensaje=str(e))

    def _en_vivo(self):
        self._estado("cargando")
        transcriptor = self._transcriptor(modelos.CHICO)
        log.info("Modelo chico cargado en %.1f s", transcriptor.carga_s)
        escucha = Escucha(self.pid, self.ruta_audio)
        self.base.estado(self.clase_id, "grabando", audio=str(self.ruta_audio))
        self.proceso = psutil.Process(self.pid)
        escucha.iniciar()
        self.escucha = escucha
        log.info("Capturando %s (pid %s)", self.app, self.pid)
        self._estado("grabando", app=self.app)

        callada = False
        def procesar(tramos):
            for inicio, _fin, audio in tramos:
                frases = [(inicio + s, t) for s, t in transcriptor.transcribir(audio)]
                self.base.agregar_segmentos(self.clase_id, "vivo", frases)
                for s, t in frases:
                    emitir("texto", clase_id=self.clase_id, inicio_s=round(s, 1), texto=t)

        mirar_app = buscar_sonido = time.monotonic()
        while not self.parar.is_set():
            procesar(escucha.paso())
            if time.monotonic() >= mirar_app:
                mirar_app = time.monotonic() + self.MIRAR_APP_CADA_S
                if not self.proceso.is_running():
                    procesar(escucha.app_cerrada())
                    if not self._esperar_app(escucha):
                        break
                elif escucha.silencio_s > self.BUSCAR_SONIDO_S and time.monotonic() >= buscar_sonido:
                    buscar_sonido = time.monotonic() + self.BUSCAR_SONIDO_S
                    self._seguir_sonido(escucha)
            if escucha.callada != callada:
                callada = escucha.callada
                emitir("aviso", clase_id=self.clase_id, tipo="silencio", activo=callada)
            if self._mirar_silencio(escucha):
                break
            self.parar.wait(0.05)
        self.parar.set()  # también si terminó sola: ya no acepta pausas
        # lo que llegó mientras Whisper trabajaba también cuenta; con la app cerrada no hay nada que esperar
        tramos = [] if self.app_cerrada else escucha.paso()
        tramos += escucha.terminar()
        self.audio_cerrado.set()
        if self.pausada:  # terminó la clase sin reanudar
            self.base.cerrar_pausa(self.clase_id, round(escucha.segundos, 1))
        procesar(tramos)
        self.base.estado(self.clase_id, "procesando", duracion_s=round(escucha.segundos, 1))
        del transcriptor
        gc.collect()  # liberar el modelo chico antes de cargar el grande

    def _post_clase(self):
        self._estado("procesando")
        transcriptor = self._transcriptor(modelos.GRANDE)
        log.info("Modelo grande cargado en %.1f s", transcriptor.carga_s)
        audio = leer_wav(self.ruta_audio)
        tramos = cortar_en_silencios(audio)
        filas = []
        for i, (inicio, tramo) in enumerate(tramos, 1):
            filas += [(inicio + s, t) for s, t in transcriptor.transcribir(tramo)]
            emitir("progreso", clase_id=self.clase_id, porcentaje=round(100 * i / len(tramos)))
        self.base.reemplazar_final(self.clase_id, filas)
        self.base.estado(self.clase_id, "lista", duracion_s=round(len(audio) / 16000, 1))
        self._estado("lista", segmentos=len(filas))
        if self.al_terminar:
            self.al_terminar(self.clase_id)

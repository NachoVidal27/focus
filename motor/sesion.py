"""Una clase de punta a punta, en un hilo aparte para que el motor siga atendiendo órdenes.

  1. Carga Whisper small y captura la app: manda cada frase a la app y la guarda como pasada 'vivo'.
  2. Al recibir "terminar", corta la captura y libera el modelo chico.
  3. Pasada post-clase: transcribe el WAV completo con large-v3-turbo y lo guarda como pasada 'final'.

Si se crea sin pid, hace solo el paso 3 (para retomar una clase que quedó a medias).
"""
import gc
import logging
import threading

from .audio import Escucha, Transcriptor, cortar_en_silencios, leer_wav
from .protocolo import emitir

log = logging.getLogger(__name__)


class Sesion(threading.Thread):
    def __init__(self, base, clase_id, ruta_audio, modelos, dispositivo, pid=None, app=None, glosario=None,
                 al_terminar=None):
        super().__init__(daemon=True, name=f"clase-{clase_id}")
        self.base, self.clase_id, self.ruta_audio = base, clase_id, ruta_audio
        self.modelos, self.dispositivo = modelos, dispositivo
        self.pid, self.app, self.glosario = pid, app, glosario
        self.al_terminar = al_terminar  # a quién avisarle cuando está la transcripción final
        self.parar = threading.Event()
        self.audio_cerrado = threading.Event()  # el WAV ya quedó completo en disco
        self.escucha = None  # existe mientras se graba
        self.pausada = False

    @property
    def grabando(self):
        return self.is_alive() and self.pid is not None and not self.parar.is_set()

    def pausar(self, si):
        """Off record: lo llama el hilo de las órdenes, para que corte ya aunque Whisper esté ocupado."""
        if self.escucha is None or not self.grabando:
            raise RuntimeError("No hay ninguna clase grabándose.")
        if si == self.pausada:
            return
        segundo = round(self.escucha.pausar(si), 1)
        self.pausada = si
        if si:
            self.base.abrir_pausa(self.clase_id, segundo)
        else:
            self.base.cerrar_pausa(self.clase_id, segundo)
        emitir("pausa", clase_id=self.clase_id, activa=si, segundo=segundo)

    def _estado(self, estado, **extra):
        emitir("estado", clase_id=self.clase_id, estado=estado, **extra)

    def run(self):
        try:
            if self.pid is not None:
                self._en_vivo()
            self._post_clase()
        except Exception as e:
            log.exception("Falló la clase %s", self.clase_id)
            self.base.estado(self.clase_id, "error", error=str(e))
            emitir("error", clase_id=self.clase_id, mensaje=str(e))

    def _en_vivo(self):
        self._estado("cargando")
        transcriptor = Transcriptor(self.modelos / "openvino-small-int8", self.dispositivo, self.glosario)
        log.info("Modelo chico cargado en %.1f s", transcriptor.carga_s)
        escucha = Escucha(self.pid, self.ruta_audio)
        self.base.estado(self.clase_id, "grabando", audio=str(self.ruta_audio))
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

        while not self.parar.is_set():
            procesar(escucha.paso())
            if escucha.callada != callada:
                callada = escucha.callada
                emitir("aviso", clase_id=self.clase_id, tipo="silencio", activo=callada)
            self.parar.wait(0.05)
        tramos = escucha.terminar()
        self.audio_cerrado.set()
        if self.pausada:  # terminó la clase sin reanudar
            self.base.cerrar_pausa(self.clase_id, round(escucha.segundos, 1))
        procesar(tramos)
        self.base.estado(self.clase_id, "procesando", duracion_s=round(escucha.segundos, 1))
        del transcriptor
        gc.collect()  # liberar el modelo chico antes de cargar el grande

    def _post_clase(self):
        self._estado("procesando")
        transcriptor = Transcriptor(self.modelos / "openvino-large-v3-turbo-int8", self.dispositivo, self.glosario)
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

"""Lo que la pantalla de primer uso le pide al motor: cómo es esta PC, probar el audio y abrir la consola de Claude.

La prueba de audio usa las mismas piezas que una clase (audio.py), pero no guarda nada: ni el WAV ni el texto.
"""
import gc
import logging
import os
import shutil
import sys
import threading
import time

import numpy as np

from . import modelos
from .audio import Captura, Conversor, Cortador, Transcriptor, buscar_app, elegir_dispositivo
from .protocolo import emitir

log = logging.getLogger(__name__)

CONSOLA = "https://platform.claude.com/settings/keys"  # la dirección no viene nunca de la ventana


def abrir_consola():
    os.startfile(CONSOLA)  # solo Windows: lo abre con el navegador de siempre


def graficos_intel():
    """El nombre de los gráficos que va a usar Whisper, o None si va a usar el procesador."""
    import openvino_genai  # noqa: F401  va antes que openvino, como en Transcriptor: al revés, el motor se cuelga al cerrarse
    import openvino as ov

    dispositivo = elegir_dispositivo()
    if dispositivo == "CPU":
        return None
    nombre = ov.Core().get_property(dispositivo, "FULL_DEVICE_NAME")  # "Intel(R) Iris(R) Xe Graphics (iGPU)"
    for sobra in ("(R)", "(TM)", "(iGPU)", "(dGPU)"):
        nombre = nombre.replace(sobra, "")
    return " ".join(nombre.split())


def revisar_pc(descarga):
    carpeta = descarga.carpeta
    while not carpeta.exists():  # la primera vez todavía no se creó
        carpeta = carpeta.parent
    try:
        graficos = graficos_intel()
    except Exception:
        log.exception("No pude ver los gráficos")
        graficos = None
    emitir("pc", windows="Windows 11" if sys.getwindowsversion().build >= 22000 else "Windows 10", graficos=graficos,
           libre=shutil.disk_usage(carpeta).free, necesita=descarga.necesita())


class PruebaDeAudio(threading.Thread):
    """Escucha una app unos segundos y dice qué entendió. Eventos "prueba" con estado:
    preparando | escuchando | transcribiendo | lista {texto} | error {codigo: sin_modelo, sin_app, sin_audio u otro}."""

    SEGUNDOS = 10
    CASI_NADA = 0.001  # por debajo de esto es silencio (el máximo es 1)

    def __init__(self, app, carpeta_modelos, dispositivo=None):
        super().__init__(daemon=True, name="prueba-audio")
        self.app, self.modelos, self.dispositivo = app, carpeta_modelos, dispositivo

    def run(self):
        try:
            self._probar()
        except Exception as e:
            log.exception("Falló la prueba de audio")
            self._estado("error", codigo="otro", mensaje=f"No pude hacer la prueba: {e}")
        gc.collect()  # el modelo no queda ocupando memoria

    def _estado(self, estado, **extra):
        emitir("prueba", app=self.app, estado=estado, **extra)

    def _probar(self):
        if not modelos.completo(self.modelos, modelos.CHICO):
            return self._estado("error", codigo="sin_modelo", mensaje="Todavía se está bajando el modelo que transcribe.")
        encontrada = buscar_app(self.app)
        if encontrada is None:
            return self._estado("error", codigo="sin_app", mensaje="No está abierta.")
        self._estado("preparando")
        transcriptor = Transcriptor(self.modelos / modelos.CHICO, self.dispositivo)
        self._estado("escuchando", segundos=self.SEGUNDOS)
        sonido = self._escuchar(encontrada[0])
        if sonido is None or np.abs(sonido).max() < self.CASI_NADA:
            return self._estado("error", codigo="sin_audio", mensaje="No llegó ningún sonido.")
        self._estado("transcribiendo")
        cortador = Cortador()
        cortador.agregar(Conversor().convertir(sonido))
        frases = [t for _, _, tramo in cortador.tramos_listos(final=True) for _, t in transcriptor.transcribir(tramo)]
        self._estado("lista", texto=" ".join(frases))  # vacío: se escucha, pero nadie habló (por ejemplo, música)

    def _escuchar(self, pid):
        captura = Captura(pid)
        captura.iniciar()
        try:
            time.sleep(self.SEGUNDOS)
        finally:
            captura.cerrar()
        return captura.leer_todo()

"""El audio de las clases se guarda solo 24 horas (decisión de arquitectura), salvo que falte transcribirlo.

Se revisa al arrancar y después cada hora: Focus queda en la bandeja y el motor puede pasar días sin reiniciarse.
"""
import logging
import threading
import time

log = logging.getLogger(__name__)
HORAS = 24
CADA_S = 3600


def borrar_audios_viejos(carpeta, sin_transcribir=()):
    """sin_transcribir: los WAV que todavía hacen falta."""
    conservar = {ruta.name for ruta in sin_transcribir}
    limite = time.time() - HORAS * 3600
    for wav in carpeta.glob("*.wav"):
        try:
            if wav.name not in conservar and wav.stat().st_mtime < limite:
                wav.unlink(missing_ok=True)
                log.info("Borrado audio viejo: %s", wav.name)
        except OSError as e:  # abierto en otro programa: se prueba de nuevo en la próxima vuelta
            log.warning("No pude borrar %s: %s", wav.name, e)


class Limpieza(threading.Thread):
    def __init__(self, carpeta, sin_transcribir=lambda: ()):
        """sin_transcribir: función, porque la lista cambia con cada clase."""
        super().__init__(daemon=True, name="limpieza")
        self.carpeta, self.sin_transcribir = carpeta, sin_transcribir

    def run(self):
        while True:
            time.sleep(CADA_S)
            try:
                borrar_audios_viejos(self.carpeta, self.sin_transcribir())
            except Exception:
                log.exception("Falló la limpieza del audio")

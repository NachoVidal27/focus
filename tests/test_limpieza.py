"""Prueba que el audio se borre a las 24 horas, sin tocar los que faltan transcribir."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from motor import limpieza


class BorrarAudio(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)

    def wav(self, nombre, horas):
        ruta = self.carpeta / nombre
        ruta.write_bytes(b"x")
        os.utime(ruta, (time.time() - horas * 3600,) * 2)
        return ruta

    def quedan(self):
        return sorted(r.name for r in self.carpeta.iterdir())

    def esperar(self, nombres):
        limite = time.monotonic() + 5
        while self.quedan() != nombres and time.monotonic() < limite:
            time.sleep(0.01)
        self.assertEqual(self.quedan(), nombres)

    def test_borra_solo_los_de_mas_de_24_horas_y_ninguno_sin_transcribir(self):
        self.wav("viejo.wav", 25)
        self.wav("nuevo.wav", 23)
        limpieza.borrar_audios_viejos(self.carpeta, [self.wav("pendiente.wav", 25)])
        self.assertEqual(self.quedan(), ["nuevo.wav", "pendiente.wav"])

    def test_uno_trabado_no_frena_a_los_demas(self):
        self.wav("a.wav", 25)
        self.wav("b.wav", 25)
        borrar = Path.unlink

        def trabado(ruta, **k):
            if ruta.name == "a.wav":
                raise PermissionError("abierto en otro programa")
            borrar(ruta, **k)

        with patch.object(Path, "unlink", trabado):
            limpieza.borrar_audios_viejos(self.carpeta)
        self.assertEqual(self.quedan(), ["a.wav"])

    def test_se_repite_sin_reiniciar_el_motor(self):
        with patch.object(limpieza, "CADA_S", 0.01):
            faltan = {self.wav("pendiente.wav", 25)}
            limpieza.Limpieza(self.carpeta, lambda: faltan).start()
            self.wav("viejo.wav", 25)
            self.esperar(["pendiente.wav"])
            faltan = set()  # ya se transcribió: la próxima vuelta lee la lista de nuevo
            self.esperar([])

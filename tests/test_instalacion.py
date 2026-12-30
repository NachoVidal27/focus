"""Prueba lo que el motor hace para la pantalla de primer uso: la PC, la prueba de audio y el tope de gasto.

    uv run python -m unittest discover tests
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock, patch

import numpy as np

from motor import instalacion, modelos
from motor.base import Base, crear_base
from motor.instalacion import PruebaDeAudio
from motor.resumen import TopeAlcanzado, frenar_si_pasa


class Prueba(unittest.TestCase):
    def probar(self, sonido=None, frases=(), completo=True, app=(1, "chrome.exe")):
        eventos = []
        transcriptor = MagicMock()
        transcriptor.transcribir.return_value = [(0, f) for f in frases]
        cortador = MagicMock()
        cortador.tramos_listos.return_value = [(0, 1, np.zeros(10))] if frases else []
        self.captura = MagicMock()
        self.captura.leer_todo.return_value = sonido
        with patch.object(instalacion, "emitir", lambda e, **d: eventos.append(d)), \
             patch.object(modelos, "completo", return_value=completo), patch.object(instalacion, "buscar_app", return_value=app), \
             patch.object(instalacion, "Transcriptor", return_value=transcriptor), patch.object(instalacion, "Cortador", return_value=cortador), \
             patch.object(instalacion, "Captura", return_value=self.captura), patch.object(PruebaDeAudio, "SEGUNDOS", 0):
            PruebaDeAudio("chrome.exe", Path("modelos")).run()
        self.assertTrue(all(e["app"] == "chrome.exe" for e in eventos))
        return eventos

    def test_dice_lo_que_entendio(self):
        eventos = self.probar(np.full((4800, 2), 0.2, np.float32), ["Hola a todos.", "Empezamos."])
        self.assertEqual([e["estado"] for e in eventos], ["preparando", "escuchando", "transcribiendo", "lista"])
        self.assertEqual(eventos[-1]["texto"], "Hola a todos. Empezamos.")
        self.captura.cerrar.assert_called_once()

    def test_musica_se_escucha_pero_sin_texto(self):
        self.assertEqual(self.probar(np.full((4800, 2), 0.2, np.float32))[-1], {"app": "chrome.exe", "estado": "lista", "texto": ""})

    def test_dice_por_que_no_pudo(self):
        casos = {"sin_audio": {"sonido": np.zeros((4800, 2), np.float32)}, "sin_app": {"app": None}, "sin_modelo": {"completo": False}}
        for codigo, caso in casos.items():
            self.assertEqual(self.probar(**caso)[-1]["codigo"], codigo)
        self.assertEqual(self.probar(None)[-1]["codigo"], "sin_audio")  # la app no mandó ni silencio


class Pc(unittest.TestCase):
    def revisar(self, graficos, build):
        eventos = []
        with tempfile.TemporaryDirectory() as t, patch.object(instalacion, "emitir", lambda e, **d: eventos.append(d)), \
             patch.object(instalacion, "graficos_intel", graficos), \
             patch.object(instalacion.sys, "getwindowsversion", lambda: Obj(build=build), create=True):
            instalacion.revisar_pc(modelos.Descarga(Path(t) / "todavia" / "no"))
        return eventos[0]

    def test_cuenta_como_es(self):
        pc = self.revisar(lambda: "Intel Iris Xe Graphics", 22631)
        self.assertEqual((pc["windows"], pc["graficos"], pc["necesita"]), ("Windows 11", "Intel Iris Xe Graphics", modelos.TOTAL + modelos.LUGAR_DE_MAS))
        self.assertGreater(pc["libre"], 0)

    def test_si_fallan_los_graficos_usa_el_procesador(self):
        with self.assertLogs(level="ERROR"):
            pc = self.revisar(MagicMock(side_effect=RuntimeError("driver")), 19045)
        self.assertEqual((pc["windows"], pc["graficos"]), ("Windows 10", None))


class Tope(unittest.TestCase):
    def test_sin_tope_no_frena_nunca(self):
        with tempfile.TemporaryDirectory() as t:
            crear_base(Path(t) / "p.db")
            base = Base(Path(t) / "p.db")
            with self.assertRaises(TopeAlcanzado):  # si no se eligió nada, 5 dólares
                frenar_si_pasa(base, 6)
            base._guardar("INSERT INTO ajustes VALUES ('tope_usd', 'sin')")
            frenar_si_pasa(base, 1000)
            base.con.close()


if __name__ == "__main__":
    unittest.main()

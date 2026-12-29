"""Prueba que Whisper use los gráficos Intel si hay, y si no el procesador.

    uv run python -m unittest discover tests
"""
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import patch

from motor.audio import elegir_dispositivo


class ElegirDispositivo(unittest.TestCase):
    def con(self, *dispositivos):
        with patch("openvino.Core", lambda: Obj(available_devices=list(dispositivos))):
            return elegir_dispositivo()

    def test_con_graficos_intel(self):
        self.assertEqual(self.con("CPU", "GPU"), "GPU.0")
        self.assertEqual(self.con("CPU", "GPU.0", "GPU.1", "NPU"), "GPU.0")

    def test_sin_graficos_intel(self):
        self.assertEqual(self.con("CPU"), "CPU")
        self.assertEqual(self.con("CPU", "NPU"), "CPU")


if __name__ == "__main__":
    unittest.main()

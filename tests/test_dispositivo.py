"""Prueba que Whisper use los gráficos Intel si hay, y si no el procesador.

    uv run python -m unittest discover tests
"""
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import patch

from motor.audio import elegir_dispositivo

INTEL, NVIDIA = "GPU: vendor=0x8086 arch=v12.0.0", "GPU: vendor=0x10de arch=v7.5.0"


class ElegirDispositivo(unittest.TestCase):
    def con(self, **placas):
        """placas: GPU_0=INTEL es el dispositivo "GPU.0". Con None, OpenVINO no sabe decir la marca."""
        placas = {nombre.replace("_", "."): marca for nombre, marca in placas.items()}

        def get_property(dispositivo, propiedad):
            self.assertEqual(propiedad, "DEVICE_ARCHITECTURE")
            if placas[dispositivo] is None:
                raise RuntimeError("propiedad desconocida")
            return placas[dispositivo]

        with patch("openvino.Core", lambda: Obj(available_devices=["CPU", *placas, "NPU"], get_property=get_property)):
            return elegir_dispositivo()

    def test_con_graficos_intel(self):
        self.assertEqual(self.con(GPU=INTEL), "GPU")
        self.assertEqual(self.con(GPU_0=INTEL, GPU_1=NVIDIA), "GPU.0")
        self.assertEqual(self.con(GPU_0=NVIDIA, GPU_1=INTEL), "GPU.1")

    def test_sin_graficos_intel(self):
        self.assertEqual(self.con(), "CPU")
        self.assertEqual(self.con(GPU=NVIDIA), "CPU")

    def test_si_no_se_sabe_la_marca_no_se_usa(self):
        with self.assertLogs("motor.audio", "WARNING"):
            self.assertEqual(self.con(GPU=None), "CPU")
            self.assertEqual(self.con(GPU_0=None, GPU_1=INTEL), "GPU.1")


if __name__ == "__main__":
    unittest.main()

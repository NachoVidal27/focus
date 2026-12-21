"""Prueba la pausa (off record) y el aviso de silencio con una app de mentira: no captura audio de verdad.

    uv run python -m unittest discover tests
"""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

import numpy as np

from motor import audio
from motor.base import Base, crear_base
from motor.sesion import Sesion

TROZO = 480  # 10 ms a 48 kHz, como los entrega ProcTap


class AppDeMentira:
    def __init__(self, pid, on_data):
        self.on_data = on_data

    def start(self):
        pass

    close = start


class Pausa(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        self.reloj = 0.0
        for parche in (patch("proctap.ProcessAudioCapture", AppDeMentira),
                       patch.object(audio, "time", Obj(monotonic=lambda: self.reloj)),
                       patch.object(audio.Cortador, "tramos_listos", lambda self, final=False: [])):
            parche.start()
            self.addCleanup(parche.stop)
        self.escucha = audio.Escucha(1, self.carpeta / "c.wav")
        self.addCleanup(self.escucha.wav.close)
        self.escucha.iniciar()

    def sonar(self, segundos, volumen=0.5):
        """La app suena; la sesión lee la cola recién al final, como cuando Whisper está ocupado."""
        t = np.arange(TROZO) / audio.HZ_CAPTURA
        trozo = np.repeat((volumen * np.sin(2 * np.pi * 400 * t)).astype(np.float32), 2).tobytes()
        for _ in range(int(segundos * 100)):
            self.escucha.captura.tap.on_data(trozo, TROZO)
        self.reloj += segundos

    def test_lo_dicho_en_pausa_no_queda_en_el_audio(self):
        self.sonar(2)
        self.assertEqual(self.escucha.pausar(True), 2)
        self.sonar(3)
        self.assertEqual(self.escucha.pausar(False), 5)
        self.sonar(2)
        self.escucha.paso()  # recién ahora se lee todo junto
        self.escucha.terminar()
        wav = audio.leer_wav(self.carpeta / "c.wav")
        hz = audio.HZ
        self.assertAlmostEqual(len(wav) / hz, 7, places=2)  # los minutos no se corren
        self.assertGreater(np.abs(wav[: 2 * hz - 200]).max(), 0.4)
        self.assertEqual(np.abs(wav[2 * hz + 200: 5 * hz - 200]).max(), 0)
        self.assertGreater(np.abs(wav[5 * hz + 200:]).max(), 0.4)

    def test_avisa_el_silencio_a_los_15_segundos_y_no_en_pausa(self):
        self.sonar(5)
        self.escucha.paso()
        for segundos, callada in ((14, False), (2, True)):
            self.reloj += segundos
            self.escucha.paso()
            self.assertEqual(self.escucha.callada, callada)
        self.escucha.pausar(True)
        self.sonar(60)
        self.escucha.paso()
        self.assertFalse(self.escucha.callada)

    def test_la_sesion_guarda_el_tramo_de_la_pausa(self):
        crear_base(self.carpeta / "p.db")
        base = Base(self.carpeta / "p.db")
        self.addCleanup(base.con.close)
        base._guardar("INSERT INTO clases (id, app, inicio) VALUES (1, 'Zoom.exe', '')")
        sesion = Sesion(base, 1, None, None, None, pid=1)
        with self.assertRaises(RuntimeError):
            sesion.pausar(True)  # todavía no está grabando
        sesion.escucha = self.escucha
        with patch.object(Sesion, "is_alive", lambda self: True), patch("motor.sesion.emitir") as emitir:
            self.sonar(2)
            sesion.pausar(True)
            sesion.pausar(True)  # apretar dos veces no abre dos pausas
            self.sonar(3)
            sesion.pausar(False)
        self.assertEqual([tuple(f) for f in base._filas("SELECT inicio_s, fin_s FROM pausas")], [(2, 5)])
        self.assertEqual([c.kwargs["activa"] for c in emitir.call_args_list], [True, False])


if __name__ == "__main__":
    unittest.main()

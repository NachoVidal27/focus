"""Prueba la pausa (off record) y el aviso de silencio con una app de mentira: no captura audio de verdad.

    uv run python -m unittest discover tests
"""
import tempfile
import threading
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
        self.pid, self.on_data = pid, on_data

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

    def clase_con_app(self, volver, espera=600, cerrar=True, fin_silencio=900, al_avisar=None, donde_suena=None):
        """Corre la parte en vivo de una sesión cuya app suena 5 s y se cierra. volver(): lo que da buscar_app."""
        crear_base(self.carpeta / "p.db")
        base = Base(self.carpeta / "p.db")
        self.addCleanup(base.con.close)
        base._guardar("INSERT INTO clases (id, app, inicio) VALUES (1, 'Zoom.exe', '')")
        prueba, vivos, eventos, informes = self, {1, 2}, [], []

        class Parar(threading.Event):
            def wait(self, s=None):  # el tiempo lo maneja el reloj de mentira
                prueba.reloj += s
                return self.is_set()

        sesion = Sesion(base, 1, self.carpeta / "s.wav", self.carpeta, "CPU", pid=1, app="Zoom.exe")
        sesion.parar, sesion.ESPERA_APP_S = Parar(), espera
        sesion.FIN_SILENCIO_S, sesion.AVISO_FIN_S = fin_silencio, 20
        self.sesion = sesion

        def emitir(evento, **datos):
            if evento != "fin_por_silencio":
                eventos.append((evento, datos.get("abierta"), datos.get("segundo")))
            if evento == "estado" and datos["estado"] == "grabando":
                self.escucha = sesion.escucha
                self.sonar(5)
                if cerrar:
                    vivos.discard(1)
                informes.append(sesion.informe())
            elif evento == "fin_por_silencio":
                eventos.append((evento, datos["termina_en_s"], round(self.reloj)))
                if al_avisar:
                    al_avisar(datos["termina_en_s"])
            elif evento == "app" and not datos["abierta"]:
                informes.append(sesion.informe())
            elif evento == "app" and datos["abierta"]:
                self.escucha = sesion.escucha
                self.sonar(5)
                sesion.parar.set()

        psutil = Obj(Process=lambda pid: Obj(pid=pid, is_running=lambda: pid in vivos))
        sesion.is_alive = lambda: True  # corre en este mismo hilo, sin start()
        with patch.multiple("motor.sesion", emitir=emitir, psutil=psutil, buscar_app=lambda _n: volver(self.reloj),
                            donde_suena=lambda _n, pid: donde_suena and donde_suena(pid),
                            Transcriptor=lambda *a: Obj(carga_s=0, transcribir=lambda _a: []),
                            time=Obj(monotonic=lambda: self.reloj)):
            sesion._en_vivo()
        pausas = [tuple(f) for f in base._filas("SELECT inicio_s, fin_s FROM pausas")]
        self.informes = informes
        self.eventos = eventos
        return sesion, audio.leer_wav(self.carpeta / "s.wav"), pausas, [e for e in eventos if e[0] == "app"]

    def test_si_la_app_vuelve_la_clase_sigue_en_el_mismo_minuto(self):
        sesion, wav, pausas, eventos = self.clase_con_app(lambda t: (2, "Zoom.exe") if t > 100 else None)
        self.assertEqual([abierta for _, abierta, _ in eventos], [False, True])
        self.assertEqual(sesion.pid, 2)
        [(inicio, fin)] = pausas
        self.assertAlmostEqual(inicio, 5, delta=1)
        self.assertAlmostEqual(fin, 100, delta=3)
        hz = audio.HZ
        self.assertAlmostEqual(len(wav) / hz, fin + 5, delta=1)
        self.assertEqual(np.abs(wav[int((inicio + 1) * hz): int((fin - 1) * hz)]).max(), 0)
        self.assertGreater(np.abs(wav[int((fin + 1) * hz):]).max(), 0.4)
        self.assertFalse(sesion.escucha.callada)
        # lo que se le cuenta a la app si se recarga: grabando desde el segundo 0, y después con la app cerrada
        self.assertEqual([(i["estado"], i["cerrada_s"]) for i in self.informes], [("grabando", None), ("grabando", inicio)])
        self.assertEqual(sesion.informe(), {"clase_id": 1, "estado": "procesando"})  # ya terminó

    def test_si_no_vuelve_termina_donde_se_cerro(self):
        sesion, wav, pausas, eventos = self.clase_con_app(lambda t: None)
        self.assertEqual([abierta for _, abierta, _ in eventos], [False])
        self.assertAlmostEqual(self.reloj, 605, delta=3)
        self.assertAlmostEqual(len(wav) / audio.HZ, 5, delta=1)
        self.assertEqual(pausas, [])
        self.assertTrue(sesion.audio_cerrado.is_set())

    def test_si_la_app_queda_abierta_y_muda_avisa_y_termina(self):
        self.clase_con_app(lambda t: None, cerrar=False, fin_silencio=60)
        avisos = [(e[1], e[2]) for e in self.eventos if e[0] == "fin_por_silencio"]
        self.assertEqual(avisos, [(20, 45)])  # a los 40 s de silencio (5 s de clase + 40), faltan 20
        self.assertAlmostEqual(self.reloj, 65, delta=1)

    def test_si_suena_por_otro_proceso_lo_sigue(self):
        def donde_suena(pid):
            if pid == 2:
                self.sesion.parar.set()
            return 2 if pid == 1 else None
        sesion, wav, pausas, eventos = self.clase_con_app(lambda t: None, cerrar=False, donde_suena=donde_suena)
        self.assertEqual((sesion.pid, sesion.escucha.captura.tap.pid), (2, 2))
        self.assertEqual((pausas, eventos), ([], []))  # para el alumno no pasó nada
        self.assertAlmostEqual(len(wav) / audio.HZ, self.reloj, delta=1)  # los minutos no se corren
        self.assertGreater(sesion.escucha.silencio_s, 3)  # cambiar de proceso no es que haya sonado

    def test_si_dice_que_sigue_el_silencio_cuenta_de_nuevo(self):
        veces = []
        def al_avisar(termina_en):
            if termina_en is not None and not veces:
                veces.append(1)
                self.sesion.seguir()
        self.clase_con_app(lambda t: None, cerrar=False, fin_silencio=60, al_avisar=al_avisar)
        avisos = [(e[1], e[2]) for e in self.eventos if e[0] == "fin_por_silencio"]
        self.assertEqual(avisos, [(20, 45), (None, 45), (20, 85)])
        self.assertAlmostEqual(self.reloj, 105, delta=1)


if __name__ == "__main__":
    unittest.main()

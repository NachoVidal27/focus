"""Prueba qué apps se ofrecen para escuchar: la que el usuario conoce, y nunca Focus.

    uv run python -m unittest discover tests
"""
import sys
import unittest
from types import ModuleType, SimpleNamespace as Obj
from unittest.mock import patch

from motor import audio


class Proceso:
    def __init__(self, pid, nombre, padre=None):
        self.pid, self._nombre, self._padre = pid, nombre, padre

    def name(self):
        return self._nombre

    def parent(self):
        return self._padre

    def ppid(self):
        return self._padre.pid if self._padre else 0

    @property
    def info(self):
        return {"name": self._nombre}


EXPLORADOR = Proceso(1, "explorer.exe")
FOCUS = Proceso(10, "focus.exe", EXPLORADOR)
MOTOR = Proceso(11, "focus-motor.exe", FOCUS)
TEAMS = Proceso(30, "ms-teams.exe", EXPLORADOR)
SUENA = Proceso(32, "msedgewebview2.exe", Proceso(31, "msedgewebview2.exe", TEAMS))


class AppsConAudio(unittest.TestCase):
    def con(self, *sesiones, pedir=audio.apps_con_audio, abiertos=()):
        """sesiones: (proceso, está sonando). abiertos: los procesos que hay, suenen o no."""
        psutil = ModuleType("psutil")
        psutil.Error, psutil.Process = type("Error", (Exception,), {}), lambda: MOTOR
        psutil.process_iter = lambda _campos: abiertos
        comtypes, pycaw = ModuleType("comtypes"), ModuleType("pycaw.pycaw")
        comtypes.CoInitialize = lambda: None
        lista = [Obj(Process=p, State=int(sonando)) for p, sonando in sesiones]
        pycaw.AudioUtilities = Obj(GetAllSessions=lambda: lista)
        with patch.dict(sys.modules, {"psutil": psutil, "comtypes": comtypes, "pycaw": ModuleType("pycaw"), "pycaw.pycaw": pycaw}):
            return pedir()

    def test_junta_los_procesos_de_una_app(self):
        chrome = Proceso(20, "chrome.exe", EXPLORADOR)
        self.assertEqual(self.con((Proceso(21, "chrome.exe", chrome), False), (Proceso(22, "chrome.exe", chrome), True)),
                         {20: ("chrome.exe", True)})

    def test_webview_se_muestra_como_su_app_pero_se_captura_el_webview(self):
        """Windows no entrega el audio de los nietos: capturando ms-teams.exe llegaría silencio."""
        self.assertEqual(self.con((SUENA, True)), {31: ("ms-teams.exe", True)})
        self.assertEqual(self.con((SUENA, False), pedir=lambda: audio.buscar_app("ms-teams.exe"), abiertos=[TEAMS]),
                         (31, "ms-teams.exe"))

    def test_si_suena_por_dos_procesos_elige_el_que_suena(self):
        for propio, webview, pid in ((True, False, 30), (False, True, 31)):
            self.assertEqual(self.con((TEAMS, propio), (SUENA, webview), pedir=lambda: audio.buscar_app("ms-teams"))[0], pid)
            self.assertEqual(self.con((TEAMS, propio), (SUENA, webview), pedir=lambda: audio.donde_suena("ms-teams.exe", pid)), None)
            self.assertEqual(self.con((TEAMS, propio), (SUENA, webview), pedir=lambda: audio.donde_suena("ms-teams.exe", 61 - pid)), pid)

    def test_una_app_abierta_que_todavia_no_suena(self):
        self.assertEqual(self.con(pedir=lambda: audio.buscar_app("ms-teams"), abiertos=[EXPLORADOR, TEAMS]), (30, "ms-teams.exe"))
        self.assertIsNone(self.con(pedir=lambda: audio.buscar_app("Zoom.exe"), abiertos=[EXPLORADOR, TEAMS]))

    def test_no_ofrece_focus_ni_un_webview_sin_app(self):
        self.assertEqual(self.con((None, True), (MOTOR, True), (Proceso(12, "msedgewebview2.exe", FOCUS), True),
                                  (Proceso(40, "msedgewebview2.exe"), True)), {})


if __name__ == "__main__":
    unittest.main()

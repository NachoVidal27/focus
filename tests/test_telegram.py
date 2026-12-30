"""Prueba qué pregunta se elige para Telegram y cómo vuelven las respuestas, con una nube de mentira.

    uv run python -m unittest discover tests
"""
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from motor import telegram
from motor.base import Base, crear_base
from motor.telegram import Desconocido, SinConexion, Telegram, clave_de, recortar

HOY = date(2026, 12, 22)
AHORA = datetime(2026, 12, 22, 9, 0, tzinfo=timezone(timedelta(hours=-3)))


class NubeDeMentira:
    def __init__(self):
        self.codigo = "0123456789abcdef"
        self.pedidos, self.respuesta, self.falla = [], {"conectado": True, "respuestas": []}, None

    def pedir(self, ruta, clave, datos=None):
        self.pedidos.append((ruta, datos))
        if self.falla:
            raise self.falla
        if ruta == "conectar":
            return {"bot": "FocusBot", "codigo": self.codigo, "enlace": "file:///C:/Windows/System32/calc.exe", "vence_en_s": 900}
        return self.respuesta


class PorTelegram(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        crear_base(Path(carpeta.name) / "p.db")
        self.base = Base(Path(carpeta.name) / "p.db")
        self.addCleanup(self.base.con.close)
        self.claves = {}
        for nombre, valor in {
            "motor.telegram.emitir": None,
            "motor.telegram.webbrowser.open": None,
            "motor.telegram.keyring.get_password": lambda s, u: self.claves.get(u),
            "motor.telegram.keyring.set_password": lambda s, u, v: self.claves.__setitem__(u, v),
            "motor.telegram.keyring.delete_password": lambda s, u: self.claves.pop(u),
        }.items():
            parche = patch(nombre, side_effect=valor)
            simulado = parche.start()
            self.addCleanup(parche.stop)
            if nombre.endswith("emitir"):
                self.emitir = simulado
            if nombre.endswith("webbrowser.open"):
                self.abrir = simulado
        self.nube = NubeDeMentira()
        self.t = Telegram(self.base, self.nube)

    def sql(self, orden, *datos):
        self.base._guardar(orden, *datos)

    def clase(self, id, materia="Bases", inicio="2026-12-21T19:00:00-03:00"):
        self.sql("INSERT INTO clases (id, materia, app, inicio) VALUES (?, ?, 'Zoom.exe', ?)", id, materia, inicio)

    def preguntas(self, clase_id, *segundos, estado="vigente", tema=None, **cambios):
        p = {"enunciado": "¿?", "opciones": ["a", "b", "c", "d"], "correcta": 1, "explicacion": "Porque sí.", **cambios}
        self.base.guardar_preguntas(clase_id, tema, "clase", estado, [{**p, "inicio_s": s} for s in segundos])

    def elegidas(self, hoy=HOY):
        return [int(p["clave"].split("|")[0]) for p in self.t.elegir_preguntas(hoy)]

    def responder(self, pregunta_id, origen="estudio", acierto=0):
        self.sql("INSERT INTO respuestas (pregunta_id, elegida, acierto, origen, fecha) VALUES (?, 0, ?, ?, '2026-12-21T23:00:00-03:00')",
                 pregunta_id, acierto, origen)

    def estados(self):
        return [c.kwargs for c in self.emitir.call_args_list if c.args == ("telegram",)]

    # ---------- qué pregunta se elige ----------

    def test_una_por_materia_de_hoy_o_de_ayer(self):
        self.clase(1)
        self.clase(2, "Redes")
        self.clase(3, inicio="2026-12-20T19:00:00-03:00")  # anteayer
        self.clase(4, inicio="2026-12-22T19:00:00-03:00")  # la de hoy ya se sube, para mañana
        for c in (1, 2, 3, 4):
            self.preguntas(c, 10, 20)
        self.assertEqual(self.elegidas(), [1, 3, 7])
        self.assertEqual(self.elegidas(HOY + timedelta(days=2)), [])  # sin clase ayer no hay pregunta

    def test_primero_lo_marcado_despues_lo_fallado_y_despues_lo_nuevo(self):
        self.clase(1)
        self.base.guardar_temas(1, [{"inicio_s": 0, "fin_s": 1000, "titulo": "A", "es_contenido": True},
                                    {"inicio_s": 1000, "fin_s": None, "titulo": "B", "es_contenido": True}])
        self.preguntas(1, 100, 200, 300, tema=1)
        self.preguntas(1, 1100, 3000, tema=2)
        self.responder(1, acierto=1)
        self.assertEqual(self.elegidas(), [2])        # la 1 ya salió: gana una nueva
        self.responder(3)
        self.assertEqual(self.elegidas(), [3])        # fallada
        self.sql("INSERT INTO marcas (clase_id, tipo, segundo) VALUES (1, 'importante', 100)")
        self.assertEqual(self.elegidas(), [3])        # "importante" no cambia el orden
        self.sql("INSERT INTO marcas (clase_id, tipo, segundo) VALUES (1, 'repasar', 2000)")
        self.assertEqual(self.elegidas(), [4])        # mismo tema que la marca
        self.sql("INSERT INTO marcas (clase_id, tipo, segundo) VALUES (1, 'repasar', 3050)")
        self.assertEqual(self.elegidas(), [5])        # justo en ese momento

    def test_las_que_no_van(self):
        self.clase(1)
        self.preguntas(1, 10, estado="sin_revisar")
        self.preguntas(1, 20, estado="descartada")
        self.preguntas(1, 30, opciones=["x" * 101, "b", "c", "d"])
        self.preguntas(1, 40, enunciado="x" * 301)
        self.preguntas(1, 50, 60)
        self.sql("INSERT INTO votos VALUES (5, -1, '2026-12-22')")
        self.assertEqual(self.elegidas(), [6])
        self.responder(6, "telegram")
        self.preguntas(1, 70)
        self.assertEqual(self.elegidas(), [])  # ya respondió la de ayer de esta materia

    def test_recortar(self):
        self.assertEqual(recortar("Corta.", 200), "Corta.")
        self.assertEqual(recortar("Es por esto. " + "Y además " * 30, 200), "Es por esto.")
        larga = recortar("palabra " * 40, 200)
        self.assertTrue(larga.endswith("palabra…") and len(larga) <= 200)

    def test_lo_que_se_sube(self):
        self.sql("INSERT INTO materias (id, nombre, color) VALUES (1, 'Bases', '#fff')")
        for titulo, fecha in (("Vieja", "2026-12-21"), ("TP3", "2026-12-24")):
            self.sql("INSERT INTO eventos (materia_id, tipo, titulo, fecha, creado) VALUES (1, 'entrega', ?, ?, 'x')", titulo, fecha)
        self.sql("INSERT INTO ajustes VALUES ('aviso_dias', '5,1'), ('telegram_hora', '08:00')")
        self.assertEqual(self.t.pendiente(AHORA), {
            "hora": "08:00", "desfase_min": -180, "preguntas": [],
            "eventos": [{"clave": "2|x", "titulo": "TP3", "materia": "Bases", "fecha": "2026-12-24", "hora": None, "dias": [5, 1]}]})

    # ---------- conectar y sincronizar ----------

    def test_conectar_y_desconectar(self):
        self.t.informar()
        self.t.conectar()
        self.nube.respuesta = {"conectado": False, "respuestas": []}
        self.t.sincronizar()
        self.nube.respuesta = {"conectado": True, "respuestas": []}
        self.t.sincronizar()
        self.t.sincronizar()  # sin novedades no se avisa otra vez
        self.t.desconectar()
        self.assertEqual([e["estado"] for e in self.estados()], ["sin_conectar", "esperando", "conectado", "sin_conectar"])
        self.assertEqual(self.claves, {})

    def test_abre_solo_telegram_aunque_la_nube_mande_otro_enlace(self):
        self.t.conectar()
        self.abrir.assert_called_once_with("https://t.me/FocusBot?start=0123456789abcdef")

    def test_un_codigo_raro_no_abre_nada(self):
        for codigo in ("", None, "0123456789abcde\n", "../../x", "0123456789abcdef&x=1"):
            self.nube.codigo = codigo
            self.t.conectar()
            self.assertEqual(self.estados()[-1]["estado"], "sin_conectar")
        self.abrir.assert_not_called()

    def test_si_nunca_abre_el_enlace_se_empieza_de_nuevo(self):
        self.t.conectar()
        self.t.esperando_hasta = 0.001  # ya venció
        self.nube.respuesta = {"conectado": False, "respuestas": []}
        self.t.sincronizar()
        self.assertEqual(self.estados()[-1], {"estado": "sin_conectar"})
        self.assertEqual(self.claves, {})

    def test_sin_internet_no_se_pierde_la_cuenta(self):
        self.claves["clave-telegram"] = "k"
        self.nube.falla = SinConexion("Sin internet")
        self.t.informar()
        self.assertEqual(self.estados(), [{"estado": "conectado", "mensaje": "Sin internet"}])
        self.t.desconectar()
        self.assertEqual(self.claves, {"clave-telegram": "k"})
        self.nube.falla = Desconocido()  # bloqueó el bot
        self.t.sincronizar()
        self.assertEqual(self.estados()[-1]["estado"], "sin_conectar")
        self.assertEqual(self.claves, {})

    def test_las_respuestas_van_a_la_app_y_despues_se_confirman(self):
        self.claves["clave-telegram"] = "k"
        self.clase(1)
        self.preguntas(1, 10)
        clave = clave_de(self.base.pregunta(1))
        self.nube.respuesta = {"conectado": True, "respuestas": [
            {"clave": clave, "elegida": 1, "respondida": int(AHORA.timestamp())},
            {"clave": "1|otra fecha", "elegida": 0, "respondida": 0}]}  # una borrada, con el id reusado
        self.t.sincronizar()
        (r,) = [c.kwargs["respuestas"] for c in self.emitir.call_args_list if c.args == ("respuestas_telegram",)]
        self.assertEqual([(x["pregunta_id"], x["elegida"], x["acierto"]) for x in r], [(1, 1, True)])
        self.assertEqual(self.nube.pedidos[-1][1]["recibidas"], [])
        self.responder(1, "telegram", 1)  # la app la guardó
        self.t.sincronizar()
        self.assertEqual(self.nube.pedidos[-1][1]["recibidas"], [clave, "1|otra fecha"])

    def test_sin_publicar_no_molesta(self):
        with patch.object(telegram, "direccion_de_la_nube", return_value=None):
            t = Telegram(self.base)
        t.informar()
        t.sincronizar()
        self.assertEqual(self.estados(), [{"estado": "no_disponible"}])


if __name__ == "__main__":
    unittest.main()

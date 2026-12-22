"""Prueba el resumen y el freno de gasto con un Claude de mentira: no usa internet ni gasta.

    uv run python -m unittest discover tests
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

from motor import claude
from motor.base import Base, crear_base
from motor.resumen import Resumidor

TEMAS = {"temas": [
    {"titulo": "Saludos", "linea_inicio": 1, "es_contenido": False},
    {"titulo": "Camino crítico", "linea_inicio": 3, "es_contenido": True},
    {"titulo": "Holguras", "linea_inicio": 6, "es_contenido": True},
    {"titulo": "Inventado", "linea_inicio": 999, "es_contenido": True}],
    "fechas": [
    {"tipo": "entrega", "titulo": "Entrega TP3", "fecha": "2026-12-26", "hora": "", "linea": 4},
    {"tipo": "parcial", "titulo": "Parcial", "fecha": "2027-01-08", "hora": "19:00", "linea": 7},
    {"tipo": "otro", "titulo": "Ya pasó", "fecha": "2026-12-01", "hora": "", "linea": 2},
    {"tipo": "otro", "titulo": "Mal escrita", "fecha": "26/12", "hora": "", "linea": 2}]}
RESUMEN = {"idea_central": "Idea", "puntos": [{"texto": "Punto", "ejemplo": "", "linea": 1}]}


def mensaje(datos, motivo="end_turn", entrada=1000, salida=1000):
    return Obj(stop_reason=motivo, content=[Obj(type="thinking"), Obj(type="text", text=json.dumps(datos))],
               usage=Obj(input_tokens=entrada, output_tokens=salida))


class ClaudeDeMentira:
    """Imita la parte de la librería que usamos: messages.create y messages.batches."""

    def __init__(self):
        self.pedidos, self.lotes, self.cancelados, self.terminado = [], {}, [], False
        self.contenidos = []
        self.motivo = {}  # tema -> stop_reason distinto del normal
        self.messages = Obj(create=self._crear, batches=Obj(
            create=self._lote, cancel=self.cancelados.append, results=lambda i: self.lotes[i],
            retrieve=lambda i: Obj(processing_status="ended" if self.terminado else "in_progress")))

    def _responder(self, pedido):
        if pedido["model"] == claude.HAIKU:
            return mensaje(TEMAS)
        titulo = pedido["messages"][0]["content"].split("Tema a resumir: ")[1].split("\n")[0]
        return mensaje(RESUMEN, self.motivo.get(titulo, "end_turn"))

    def _crear(self, **pedido):
        self.pedidos.append(pedido["model"])
        self.contenidos.append(pedido["messages"][0]["content"])
        return self._responder(pedido)

    def _lote(self, requests):
        lote_id = f"lote-{len(self.lotes)}"
        self.lotes[lote_id] = [Obj(custom_id=r["custom_id"], result=Obj(type="succeeded", message=self._responder(r["params"])))
                               for r in requests]
        return Obj(id=lote_id)


class Resumen(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        crear_base(Path(carpeta.name) / "p.db")
        self.base = Base(Path(carpeta.name) / "p.db")
        self.addCleanup(self.base.con.close)
        self.base._guardar("INSERT INTO clases (id, materia, app, inicio) VALUES (1, 'Gestión', 'Zoom.exe', '2026-12-21T19:00:00-03:00')")
        self.base.reemplazar_final(1, [(i * 10.0, f"frase {i}") for i in range(9)])
        self.claude = ClaudeDeMentira()
        self.r = Resumidor(self.base, crear_cliente=lambda clave=None: self.claude)
        parche = patch("motor.resumen.emitir")
        self.eventos = parche.start()
        self.addCleanup(parche.stop)

    def estado(self):
        return self.base._filas("SELECT * FROM resumenes WHERE clase_id = 1")[0]

    def test_anota_las_fechas_dichas_en_clase(self):
        self.r.resumir(1, express=True)
        fechas = self.base._filas("SELECT tipo, titulo, fecha, hora, inicio_s, cita FROM fechas_detectadas ORDER BY fecha")
        self.assertEqual([tuple(f) for f in fechas], [
            ("entrega", "Entrega TP3", "2026-12-26", None, 40.0, "frase 4"),
            ("parcial", "Parcial", "2027-01-08", "19:00", 70.0, "frase 7")])  # sin la pasada ni la mal escrita
        self.assertIn("lunes 2026-12-21", self.claude.contenidos[0])

    def test_express(self):
        self.r.resumir(1, express=True)
        self.assertEqual(self.estado()["estado"], "listo")
        temas = self.base.temas(1)
        self.assertEqual([(t["inicio_s"], t["fin_s"]) for t in temas], [(0, 30), (30, 60), (60, None)])
        self.assertIsNone(temas[0]["resumen"])  # la charla no se resume
        self.assertEqual(json.loads(temas[1]["resumen"])["puntos"][0]["inicio_s"], 40)  # línea 1 del tramo
        # Haiku (1000 + 1000 tokens) + dos temas de Sonnet a precio completo
        self.assertAlmostEqual(self.base.gasto_del_mes(), 0.0006 + 2 * 0.012)

    def test_lote_a_mitad_de_precio(self):
        self.r.resumir(1, express=False)
        self.assertEqual(self.estado()["estado"], "en_lote")
        self.assertGreater(self.base.gasto_del_mes(), 0.03)  # reservado mientras se espera
        self.r.resumir(1, express=False)  # pedirlo de nuevo no manda otro lote
        self.assertEqual(len(self.claude.lotes), 1)
        self.claude.terminado = True
        self.r.revisar_lotes()
        self.r.revisar_lotes()  # la segunda vez no vuelve a cobrar
        self.assertEqual(self.estado()["estado"], "listo")
        self.assertAlmostEqual(self.base.gasto_del_mes(), 0.0006 + 2 * 0.006)

    def test_express_cancela_el_lote_pero_anota_su_costo(self):
        self.r.resumir(1, express=False)
        self.r.resumir(1, express=True)
        self.assertEqual(self.claude.cancelados, ["lote-0"])
        self.assertEqual(self.estado()["estado"], "listo")
        self.claude.terminado = True
        self.r.revisar_lotes()
        self.assertAlmostEqual(self.base.gasto_del_mes(), 0.0006 + 2 * 0.012 + 2 * 0.006)
        self.assertEqual(self.claude.pedidos.count(claude.HAIKU), 1)  # los temas no se pagan dos veces

    def test_tope(self):
        self.base._guardar("INSERT INTO ajustes VALUES ('tope_usd', '0.01')")
        self.r.resumir(1, express=True)
        self.assertEqual(self.estado()["estado"], "frenado")
        self.assertNotIn(claude.SONNET, self.claude.pedidos)
        self.base._guardar("UPDATE ajustes SET valor = '5'")
        self.r.resumir(1, express=True)
        self.assertEqual(self.estado()["estado"], "listo")

    def test_un_tema_falla_y_se_reintenta_solo_ese(self):
        self.claude.motivo = {"Holguras": "refusal"}
        self.r.resumir(1, express=True)
        self.assertEqual(self.estado()["estado"], "error")
        self.assertIsNotNone(self.base.temas(1)[1]["resumen"])
        self.claude.motivo, self.claude.pedidos = {}, []
        self.r.resumir(1, express=True)
        self.assertEqual(self.claude.pedidos, [claude.SONNET])
        self.assertEqual(self.estado()["estado"], "listo")

    def test_sin_clave(self):
        self.r.crear_cliente = lambda clave=None: None
        self.r.resumir(1, express=False)
        self.assertIn("clave", self.estado()["error"])

    def test_haiku_cobra_mas_arriba_de_100_mil(self):
        self.assertAlmostEqual(claude.costo(claude.HAIKU, 100_000, 0), 0.01)
        self.assertAlmostEqual(claude.costo(claude.HAIKU, 200_000, 0), 0.10)


if __name__ == "__main__":
    unittest.main()

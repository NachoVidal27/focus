"""Prueba las preguntas en vivo y del cuestionario con un Claude de mentira: no usa internet ni gasta.

    uv run python -m unittest discover tests
"""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

from motor import claude, preguntas
from motor.base import Base, crear_base
from motor.preguntas import Preguntador
from motor.resumen import Resumidor


def pregunta(enunciado="¿Por qué?", linea=1, **cambios):
    return {"enunciado": enunciado, "correcta": "Sí", "distractores": ["No", "Tal vez", "Nunca"], "explicacion": "Porque sí.",
            "linea": linea, **cambios}


class ClaudeDeMentira:
    def __init__(self):
        self.contenidos, self.respuestas, self.falla = [], [], None
        self.messages = Obj(create=self._crear)

    def _crear(self, **pedido):
        contenido = pedido["messages"][0]["content"]
        self.contenidos.append(contenido)
        if self.falla:
            raise self.falla
        if self.respuestas:
            datos = self.respuestas.pop(0)
        else:
            datos = {"preguntas": [pregunta(f"Pregunta {len(self.contenidos)}.{i}") for i in range(5)]}
        return Obj(stop_reason="end_turn", content=[Obj(type="text", text=json.dumps(datos))],
                   usage=Obj(input_tokens=1000, output_tokens=1000))


class Preguntas(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        crear_base(Path(carpeta.name) / "p.db")
        self.base = Base(Path(carpeta.name) / "p.db")
        self.addCleanup(self.base.con.close)
        self.base._guardar("INSERT INTO clases (id, materia, app, inicio) VALUES (1, 'Gestión', 'Zoom.exe', '2026-12-21T19:00:00-03:00')")
        self.claude = ClaudeDeMentira()
        self.p = Preguntador(self.base, crear_cliente=lambda: self.claude)
        parche = patch("motor.preguntas.emitir")
        self.emitir = parche.start()
        self.addCleanup(parche.stop)
        self.sesion = Obj(clase_id=1, grabando=True)

    def hablar(self, desde_min, hasta_min, texto="una frase bastante larga sobre el camino crítico del proyecto"):
        self.base.agregar_segmentos(1, "vivo", [(s, texto) for s in range(desde_min * 60, hasta_min * 60 + 1, 10)])

    def eventos(self, nombre):
        return [c.kwargs for c in self.emitir.call_args_list if c.args == (nombre,)]

    def con_temas(self):
        self.base.reemplazar_final(1, [(i * 10.0, f"frase {i}") for i in range(9)])
        self.base.guardar_temas(1, [
            {"inicio_s": 0, "fin_s": 30, "titulo": "Saludos", "es_contenido": False},
            {"inicio_s": 30, "fin_s": 60, "titulo": "Camino crítico", "es_contenido": True},
            {"inicio_s": 60, "fin_s": None, "titulo": "Holguras", "es_contenido": True}])

    def estado(self):
        return self.base._filas("SELECT * FROM cuestionarios WHERE clase_id = 1")[0]

    # ---------- en vivo ----------

    def test_apagadas_por_defecto(self):
        self.hablar(0, 30)
        self.p.mirar_clase()
        self.assertEqual(self.claude.contenidos, [])

    def test_en_vivo_cada_tanto_y_sin_repetir(self):
        self.p.activar(self.sesion, 15)
        self.hablar(0, 14)
        self.p.mirar_clase()
        self.assertEqual(self.claude.contenidos, [])  # todavía no pasaron 15 minutos
        self.hablar(15, 15)
        self.p.mirar_clase()
        self.p.mirar_clase()
        self.assertEqual(len(self.claude.contenidos), 1)
        self.assertEqual(self.eventos("preguntas"), [{"clase_id": 1, "cantidad": 2}])  # vinieron 5: se guardan 2
        self.hablar(16, 30)
        self.p.mirar_clase()
        self.assertIn("- Pregunta 1.0", self.claude.contenidos[1])  # le decimos lo que ya preguntó
        self.assertEqual({p["estado"] for p in self.base.preguntas(1)}, {"sin_revisar"})

    def test_activarlas_tarde_pregunta_solo_por_lo_ultimo(self):
        self.hablar(0, 40, "viejo " * 12)
        self.hablar(41, 60, "nuevo " * 12)
        self.p.activar(self.sesion, 15)
        self.p.mirar_clase()
        self.assertNotIn("viejo", self.claude.contenidos[0])

    def test_sin_contenido_no_hay_aviso(self):
        self.p.activar(self.sesion, 5)
        self.base.agregar_segmentos(1, "vivo", [(10, "hola"), (400, "¿se escucha?")])
        self.p.mirar_clase()
        self.assertEqual(self.claude.contenidos, [])  # ni se le pide a Claude
        self.hablar(7, 13)
        self.claude.respuestas = [{"preguntas": []}]  # charla: Claude dice que no da para preguntar
        self.p.mirar_clase()
        self.assertEqual(len(self.claude.contenidos), 1)
        self.assertEqual(self.eventos("preguntas"), [])

    def test_el_tope_las_apaga_y_avisa(self):
        self.base._guardar("INSERT INTO ajustes VALUES ('tope_usd', '0')")
        self.hablar(0, 15)
        self.p.activar(self.sesion, 15)
        self.p.mirar_clase()
        self.assertEqual(self.claude.contenidos, [])
        aviso = self.eventos("preguntas_vivo")[-1]
        self.assertFalse(aviso["activas"])
        self.assertIn("tope", aviso["mensaje"])

    def test_un_corte_de_internet_reintenta_mas_tarde(self):
        import anthropic
        self.claude.falla = anthropic.APIConnectionError(request=None)
        self.hablar(0, 15)
        self.p.activar(self.sesion, 15)
        self.p.mirar_clase()
        self.p.mirar_clase()  # enseguida no insiste
        self.assertEqual(len(self.claude.contenidos), 1)
        self.claude.falla, self.p.no_antes = None, 0
        self.p.mirar_clase()
        self.assertEqual(len(self.eventos("preguntas")), 1)

    def test_al_terminar_la_clase_se_apagan(self):
        self.p.activar(self.sesion, 15)
        self.sesion.grabando = False
        self.p.mirar_clase()
        self.assertFalse(self.p.activas_en(1))

    # ---------- al terminar ----------

    def test_crea_por_tema_y_no_vuelve_a_pagar(self):
        self.con_temas()
        self.p.preparar(1)
        self.p.preparar(1)
        self.assertEqual(self.estado()["estado"], "listo")
        self.assertEqual(len(self.claude.contenidos), 2)  # la charla no lleva preguntas
        self.assertEqual(sorted(p["tema_id"] for p in self.base.preguntas(1)), [2] * 4 + [3] * 4)
        for p in self.base.preguntas(1):
            self.assertEqual(json.loads(p["opciones"])[p["correcta"]], "Sí")
        self.assertEqual({p["inicio_s"] for p in self.base.preguntas(1)}, {40, 70})  # línea 1 de cada tramo
        self.assertAlmostEqual(self.base.gasto_del_mes(), 2 * 0.0006)
        self.p.preparar(1, mas=True)
        self.assertEqual(len(self.base.preguntas(1)), 16)
        self.assertIn("no las repitas", self.claude.contenidos[-1])

    def test_descarta_las_incompletas(self):
        self.con_temas()
        malas = [pregunta(distractores=["No"]), pregunta(distractores=["sí", "No", "Nunca"]), pregunta(linea=99),
                 pregunta(explicacion=" ")]
        self.claude.respuestas = [{"preguntas": [*malas, pregunta("Buena")]}, {"preguntas": []}]
        self.p.preparar(1)
        self.assertEqual([p["enunciado"] for p in self.base.preguntas(1)], ["Buena"])

    def test_revisa_las_de_vivo(self):
        self.con_temas()
        lista = [{"enunciado": e, "opciones": ["Sí", "No", "Tal vez", "Nunca"], "correcta": 0, "explicacion": "x", "inicio_s": s}
                 for e, s in (("Bien", 35.0), ("Mal oída", 40.0), ("Sin respaldo", 65.0), ("Olvidada", 70.0))]
        self.base.guardar_preguntas(1, None, "vivo", "sin_revisar", lista)
        self.claude.respuestas = [{"revisiones": [
            {"numero": 0, "veredicto": "bien", **pregunta("", 0)},
            {"numero": 1, "veredicto": "corregir", **pregunta("Corregida", 7)},
            {"numero": 2, "veredicto": "descartar", **pregunta("", 0)}]}]
        self.p.preparar(1)
        vivo = {p["enunciado"]: (p["estado"], p["tema_id"]) for p in self.base.preguntas(1) if p["origen"] == "vivo"}
        self.assertEqual(vivo["Bien"], ("vigente", 2))
        self.assertEqual(vivo["Corregida"], ("vigente", 3))
        self.assertEqual({vivo[e][0] for e in ("Mal oída", "Sin respaldo", "Olvidada")}, {"descartada"})

    def test_los_votos_guian_las_siguientes(self):
        self.con_temas()
        self.p.preparar(1)
        ids = [p["id"] for p in self.base.preguntas(1)]
        self.base._guardar("INSERT INTO votos VALUES (?, 1, '2026-12-22'), (?, -1, '2026-12-22')", ids[0], ids[1])
        self.p.preparar(1, mas=True)
        self.assertIn("le sirvieron:", self.claude.contenidos[-1])
        self.assertIn("evitá ese estilo", self.claude.contenidos[-1])

    def test_tope_y_reintento(self):
        self.con_temas()
        self.base._guardar("INSERT INTO ajustes VALUES ('tope_usd', '0')")
        self.p.preparar(1)
        self.assertEqual(self.estado()["estado"], "frenado")
        self.base._guardar("UPDATE ajustes SET valor = '5'")
        self.claude.respuestas = [{"mal": 1}]  # un tema falla
        with patch.object(preguntas, "ThreadPoolExecutor", lambda n: __import__("concurrent.futures").futures.ThreadPoolExecutor(1)):
            self.p.preparar(1)
        self.assertEqual(self.estado()["estado"], "error")
        self.assertEqual(len(self.base.preguntas(1)), 4)
        self.p.preparar(1)
        self.assertEqual(self.estado()["estado"], "listo")
        self.assertEqual(len(self.base.preguntas(1)), 8)

    def test_salen_solas_despues_de_los_temas(self):
        pedidas = []
        r = Resumidor(self.base, crear_cliente=lambda: None, al_tener_temas=pedidas.append)
        with patch("motor.resumen.emitir"):
            r._resumir_y_avisar(1, express=False)
            self.assertEqual(pedidas, [])  # sin temas todavía no hay de qué preguntar
            self.con_temas()
            r._resumir_y_avisar(1, express=False)
        self.assertEqual(pedidas, [1])

    # ---------- para repasar ----------

    def test_para_repasar_sale_al_acertar_otro_dia(self):
        self.con_temas()
        self.p.preparar(1)
        def responder(acierto, fecha):
            self.base._guardar("INSERT INTO respuestas (pregunta_id, elegida, acierto, origen, fecha) VALUES (1, 0, ?, 'estudio', ?)", acierto, fecha)
            return len(self.base._filas("SELECT * FROM para_repasar"))
        self.assertEqual(responder(1, "2026-12-20T20:00:00-03:00"), 0)
        self.assertEqual(responder(0, "2026-12-21T20:00:00-03:00"), 1)
        self.assertEqual(responder(1, "2026-12-21T20:05:00-03:00"), 1)  # el mismo día no alcanza
        self.assertEqual(responder(1, "2026-12-22T09:00:00-03:00"), 0)
        self.assertEqual(responder(0, "2026-12-23T09:00:00-03:00"), 1)  # volvió a fallarla


if __name__ == "__main__":
    unittest.main()

"""Prueba el chat con un Claude y un modelo de búsqueda de mentira: no usa internet, no gasta ni baja nada.

    uv run python -m unittest discover tests
"""
import json
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

import numpy as np

from motor import busqueda
from motor.base import Base, crear_base
from motor.chat import Chat

SIGNIFICADOS = {"camino": 0, "ruta": 0, "holgura": 1, "margen": 1, "riesgo": 2}  # "ruta" quiere decir "camino"


class HuellasDeMentira:
    def __init__(self):
        self.falla, self.liberado = None, 0

    def _calcular(self, textos):
        if self.falla:
            raise self.falla
        filas = np.full((len(textos), 4), 0.01, dtype=np.float32)
        for fila, texto in zip(filas, textos):
            for palabra, eje in SIGNIFICADOS.items():
                fila[eje] += palabra in texto.lower()
        return filas / np.linalg.norm(filas, axis=1, keepdims=True)

    de_fragmentos = de_preguntas = _calcular

    def liberar(self, solo_si_ocioso=False):
        self.liberado += not solo_si_ocioso


class ClaudeDeMentira:
    """Contesta citando los bloques que se le indiquen; al resumir, devuelve lo que haya en aprendido."""

    def __init__(self):
        self.pedidos, self.citar, self.falla = [], [(0, 0)], None
        self.aprendido = {"titulo": "Camino crítico", "puntos": [{"texto": "Es la ruta más larga.", "fuente": 0}]}
        self.messages = Obj(create=self._crear, stream=self._stream)

    def _mensaje(self, texto, citas=()):
        return Obj(stop_reason="end_turn", usage=Obj(input_tokens=1000, output_tokens=100), content=[Obj(
            type="text", text=texto,
            citations=[Obj(type="search_result_location", search_result_index=f, start_block_index=b) for f, b in citas])])

    def _crear(self, **pedido):
        self.pedidos.append(pedido)
        if self.falla:
            raise self.falla
        return self._mensaje(json.dumps(self.aprendido))

    def _stream(self, **pedido):
        self.pedidos.append(pedido)
        if self.falla:
            raise self.falla
        mensaje = self._mensaje("Es la ruta más larga.", self.citar)
        flujo = Obj(text_stream=["Es la ruta ", "más larga."], get_final_message=lambda: mensaje)

        class Contexto:
            __enter__ = lambda _: flujo
            __exit__ = lambda *_: False
        return Contexto()


class PruebaChat(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        crear_base(Path(carpeta.name) / "p.db")
        self.base = Base(Path(carpeta.name) / "p.db")
        self.addCleanup(self.base.con.close)
        self.base._guardar("INSERT INTO materias (id, nombre, color) VALUES (1, 'Gestión', '#fff')")
        self.clase(1, "Gestión", ["el camino crítico", "marca la duración"])
        self.clase(2, "Redes", ["el camino de un paquete"])
        self.clase(3, "Gestión", ["la holgura es lo que se puede atrasar", "el PERT usa tres tiempos"])
        self.claude, self.huellas, self.grabando = ClaudeDeMentira(), HuellasDeMentira(), False
        self.chat = Chat(self.base, self.huellas, grabando=lambda: self.grabando, crear_cliente=lambda: self.claude)
        parche = patch("motor.chat.emitir")
        self.emitir = parche.start()
        self.addCleanup(parche.stop)

    def clase(self, i, materia, frases):
        self.base._guardar("INSERT INTO clases (id, materia, app, inicio) VALUES (?, ?, 'Zoom.exe', '2026-12-21T19:00:00-03:00')", i, materia)
        self.base.reemplazar_final(i, [(n * 100.0, f) for n, f in enumerate(frases)])

    def eventos(self, nombre):
        return [c.kwargs for c in self.emitir.call_args_list if c.args == (nombre,)]

    def fuentes(self, pedido=-1):
        """Lo que leyó Claude, sin la pregunta: [(titulo, [texto])]"""
        return [(b["title"], [t["text"] for t in b["content"]]) for b in self.claude.pedidos[pedido]["messages"][-1]["content"][:-1]]

    def filas(self, tabla):
        return self.base._filas(f"SELECT * FROM {tabla}")

    # ---------- fragmentos ----------

    def test_fragmentar_no_corta_frases_ni_pierde_nada(self):
        segmentos = [(i * 10.0, f"frase número {i} " + "x" * 200) for i in range(20)]
        fragmentos = busqueda.fragmentar(segmentos)
        self.assertGreater(len(fragmentos), 1)
        self.assertEqual(" ".join(t for *_, t in fragmentos), " ".join(t for _, t in segmentos))
        for (_, fin, _), (inicio, *_) in zip(fragmentos, fragmentos[1:]):
            self.assertEqual(fin, inicio)
        self.assertGreater(fragmentos[-1][1], segmentos[-1][0])  # la última frase queda adentro
        self.assertEqual(busqueda.fragmentar([]), [])

    def test_prepara_de_a_una_y_no_repite(self):
        for _ in range(5):
            self.chat.mirar()
        self.assertEqual({f["clase_id"] for f in self.filas("fragmentos")}, {1, 2, 3})
        self.assertEqual(self.base.clases_sin_huellas(busqueda.MODELO), [])

    def test_otra_transcripcion_rehace_los_fragmentos(self):
        self.chat.preparar_clase(1)
        self.base.reemplazar_final(1, [(0.0, "texto corregido")])
        self.assertEqual(self.base.fragmentos_con_palabras("camino", "Gestión", None, 9), [])
        self.assertIn(1, self.base.clases_sin_huellas(busqueda.MODELO))

    def test_borrar_la_clase_tambien_la_saca_del_buscador(self):
        self.chat.preparar_clase(1)
        self.base._guardar("DELETE FROM clases WHERE id = 1")
        self.assertEqual(self.base.fragmentos_con_palabras("camino", "Gestión", None, 9), [])
        self.base._guardar("INSERT INTO fragmentos_palabras (fragmentos_palabras) VALUES ('integrity-check')")

    # ---------- buscar ----------

    def test_encuentra_por_significado_y_no_mezcla_materias(self):
        self.chat.responder("Gestión", "¿Cuál es la ruta más larga?")
        self.assertIn("el camino crítico", self.fuentes()[0][1])
        self.assertNotIn("el camino de un paquete", str(self.fuentes()))

    def test_encuentra_por_palabras_sin_tildes_ni_terminacion(self):
        self.huellas.falla = OSError("sin internet")
        self.chat.responder("Gestión", "¿Qué usa el pert?")
        self.assertIn("el PERT usa tres tiempos", str(self.fuentes()))
        self.assertEqual(self.eventos("chat")[-1]["estado"], "listo")
        self.assertIsNone(busqueda.consulta_palabras("¿Y qué es eso?"))
        self.assertEqual(busqueda.consulta_palabras("normalización"), '"normalizaci"*')
        self.base.fragmentos_con_palabras(busqueda.consulta_palabras('¿"OR" * AND (x NEAR: y^2'), "Gestión", None, 9)

    def test_solo_esta_clase(self):
        self.chat.responder("Gestión", "camino y holgura", clase_id=3)
        self.assertNotIn("camino crítico", str(self.fuentes()))
        self.assertIn("Clase 2, lunes 21/12", self.fuentes()[0][0])  # la segunda de Gestión, no la 3

    def test_la_repregunta_busca_con_la_anterior(self):
        self.chat.responder("Gestión", "¿Qué es la holgura?")
        self.chat.buscar = lambda materia, preguntas, clase: self.assertEqual(
            preguntas, ["¿Y un ejemplo?", "¿Qué es la holgura? ¿Y un ejemplo?"]) or [1]
        self.chat.responder("Gestión", "¿Y un ejemplo?")
        self.assertEqual([m["role"] for m in self.claude.pedidos[-1]["messages"]], ["user", "assistant", "user"])

    def test_combinar_premia_estar_en_las_dos(self):
        self.assertEqual(busqueda.combinar([[1, 2, 3], [4, 2]], 2)[0], 2)

    # ---------- responder ----------

    def test_respuesta_con_citas_al_minuto(self):
        self.base.guardar_temas(1, [{"inicio_s": 0, "fin_s": None, "titulo": "Camino crítico", "es_contenido": True}])
        self.claude.citar = [(1, 1), (0, 0)]  # la segunda frase del fragmento y el índice de clases
        self.chat.responder("Gestión", "¿Qué es el camino crítico?", clase_id=1)
        self.assertEqual(self.fuentes()[0], ("Índice de las clases y sus temas", ["Clase 1, lunes 21/12: Camino crítico"]))
        eventos = self.eventos("chat")
        self.assertEqual("".join(e["trozo"] for e in eventos if e["estado"] == "escribiendo"), "Es la ruta más larga.")
        self.assertEqual(eventos[-1]["citas"], [{"clase_id": 1, "inicio_s": 100.0}])
        self.assertEqual([m["rol"] for m in self.filas("chat_mensajes")], ["user", "assistant"])
        self.assertEqual(self.filas("gastos")[0]["uso"], "chat")

    def test_citas_seguidas_son_una_sola(self):
        citas = [{"clase_id": 1, "inicio_s": s} for s in (300.0, 10.0, 40.0, None)] + [{"clase_id": 2, "inicio_s": None}]
        self.assertEqual(self.chat._elegir_citas(citas), [citas[1], citas[0], citas[4]])

    def test_grabando_no_responde_ni_prepara(self):
        self.grabando = True
        self.chat.mirar()
        self.chat.responder("Gestión", "¿Qué es el camino crítico?")
        self.assertEqual(self.filas("fragmentos"), [])
        self.assertEqual(self.claude.pedidos, [])
        self.assertEqual(self.eventos("chat")[-1]["estado"], "error")
        self.assertEqual(self.huellas.liberado, 1)

    def test_el_tope_frena(self):
        self.base._guardar("INSERT INTO ajustes VALUES ('tope_usd', '0')")
        self.chat.responder("Gestión", "¿Qué es el camino crítico?")
        self.assertEqual(self.claude.pedidos, [])
        self.assertIn("tope", self.eventos("chat")[-1]["mensaje"])
        self.assertEqual(self.filas("chat_mensajes"), [])

    # ---------- lo aprendido ----------

    def test_al_cerrar_queda_lo_aprendido_y_no_la_conversacion(self):
        self.chat.responder("Gestión", "¿Qué es el camino crítico?", clase_id=1)
        self.claude.citar = []
        self.chat._cerrar_y_resumir("Gestión")
        self.assertEqual(self.filas("chats") + self.filas("chat_mensajes"), [])
        [a] = self.filas("aprendido")
        self.assertEqual(json.loads(a["puntos"]), [{"texto": "Es la ruta más larga.", "cita": self.eventos("chat")[-1]["citas"][0]}])
        self.base._guardar("UPDATE materias SET nombre = 'Gestión de proyectos' WHERE id = 1")
        self.assertEqual(self.filas("aprendido")[0]["materia"], "Gestión de proyectos")

    def test_sin_nada_aprendido_no_guarda(self):
        self.chat.responder("Gestión", "¿Qué hora es?")
        self.claude.aprendido = {"titulo": "", "puntos": []}
        self.chat._cerrar_y_resumir("Gestión")
        self.assertEqual(self.filas("chats") + self.filas("aprendido"), [])

    def test_si_falla_el_resumen_se_conserva_y_reintenta(self):
        self.chat.responder("Gestión", "¿Qué es el camino crítico?")
        self.claude.falla = OSError("sin internet")
        self.chat._cerrar_y_resumir("Gestión")
        self.assertEqual(len(self.filas("chat_mensajes")), 2)
        self.assertIsNone(self.base.chat_abierto("Gestión"))  # la próxima pregunta arranca otra
        self.claude.falla, self.chat.resumir_no_antes = None, 0
        self.chat.mirar()
        self.assertEqual(len(self.filas("aprendido")), 1)

    def test_una_conversacion_quieta_se_cierra_sola(self):
        self.chat.responder("Gestión", "¿Qué es el camino crítico?")
        self.chat.mirar()
        self.assertEqual(self.filas("aprendido"), [])
        hace_una_hora = (datetime.now().astimezone() - timedelta(hours=1)).isoformat(timespec="seconds")
        self.base._guardar("UPDATE chats SET actualizado = ?", hace_una_hora)
        self.chat.mirar()
        self.assertEqual(len(self.filas("aprendido")), 1)


if __name__ == "__main__":
    unittest.main()

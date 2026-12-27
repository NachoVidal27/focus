"""Prueba la lectura de archivos, el glosario y el uso del material, con un Claude de mentira: no usa internet ni gasta.

    uv run python -m unittest discover tests
"""
import ctypes
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

import pypdfium2 as pdfium
from pypdfium2 import raw

from motor import busqueda, claude, lectura
from motor.audio import LETRAS_GLOSARIO, texto_glosario
from motor.base import Base, crear_base
from motor.material import Lector
from motor.preguntas import Preguntador
from tests.test_chat import ClaudeDeMentira as ClaudeChat, HuellasDeMentira
from motor.chat import Chat

A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"'
R = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
MC = 'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
FOTO = object()  # una página que es una imagen


def hacer_pdf(ruta, paginas):
    """paginas: un texto, FOTO, o None para una hoja en blanco."""
    pdf = pdfium.PdfDocument.new()
    for contenido in paginas:
        pagina = pdf.new_page(600, 800)
        if contenido is FOTO:
            bitmap = pdfium.PdfBitmap.new_native(60, 80, raw.FPDFBitmap_BGR)
            bitmap.fill_rect((200, 200, 200, 255), 0, 0, 60, 80)
            imagen = pdfium.PdfImage.new(pdf)
            imagen.set_bitmap(bitmap)
            imagen.set_matrix(pdfium.PdfMatrix().scale(600, 800))
            pagina.insert_obj(imagen)
        elif contenido:
            fuente = raw.FPDFText_LoadStandardFont(pdf, b"Helvetica")
            texto = raw.FPDFPageObj_CreateTextObj(pdf, fuente, 12)
            datos = (contenido + "\0").encode("utf-16-le")
            raw.FPDFText_SetText(texto, ctypes.cast(ctypes.create_string_buffer(datos), raw.FPDF_WIDESTRING))
            raw.FPDFPageObj_Transform(texto, 1, 0, 0, 1, 50, 700)
            raw.FPDFPage_InsertObject(pagina, texto)
        pagina.gen_content()
    pdf.save(str(ruta))


def hacer_zip(ruta, archivos):
    with zipfile.ZipFile(ruta, "w") as z:
        for nombre, texto in archivos.items():
            z.writestr(nombre, texto)


def hacer_pptx(ruta):
    """Tres diapositivas; el orden de la presentación es 2, 1, 3, y la 3 es solo una imagen."""
    def hoja(cuerpo):
        return f"<p:sld {A} {P} {MC}>{cuerpo}</p:sld>"
    hacer_zip(ruta, {
        "ppt/presentation.xml": f'<p:presentation {P} {R}><p:sldIdLst><p:sldId id="256" r:id="b"/><p:sldId id="257" r:id="a"/>'
                                '<p:sldId id="258" r:id="c"/></p:sldIdLst></p:presentation>',
        "ppt/_rels/presentation.xml.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                                           '<Relationship Id="a" Target="slides/slide1.xml"/><Relationship Id="b" Target="/ppt/slides/slide2.xml"/>'
                                           '<Relationship Id="c" Target="slides/slide3.xml"/></Relationships>',
        "ppt/slides/slide1.xml": hoja("<a:p><a:r><a:t>Hol</a:t></a:r><a:r><a:t>gura</a:t></a:r></a:p>"
                                      "<mc:Fallback><a:p><a:r><a:t>repetido</a:t></a:r></a:p></mc:Fallback>"),
        "ppt/slides/slide2.xml": hoja("<a:p><a:r><a:t>Carátula</a:t></a:r></a:p>"),
        "ppt/slides/slide3.xml": hoja("<p:pic/>")})


class ClaudeDeMentira:
    def __init__(self):
        self.pedidos, self.respuestas = [], []
        self.messages = Obj(create=self._crear)

    def _crear(self, **pedido):
        self.pedidos.append(pedido)
        datos = self.respuestas.pop(0) if self.respuestas else {"terminos": []}
        if isinstance(datos, Exception):
            raise datos
        return Obj(stop_reason="end_turn", content=[Obj(type="text", text=json.dumps(datos))],
                   usage=Obj(input_tokens=1000, output_tokens=100))


class Lectura(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)

    def test_pdf_con_texto_fotos_y_hojas_en_blanco(self):
        hacer_pdf(self.carpeta / "a.pdf", ["Primera página, con la definición de holgura", FOTO, None, "Última"])
        paginas, total, faltan = lectura.leer(self.carpeta / "a.pdf", "pdf")
        self.assertEqual([n for n, _ in paginas], [1, 4])
        self.assertIn("holgura", paginas[0][1])
        self.assertEqual((total, faltan), (4, [2]))
        parte = self.carpeta / "b.pdf"
        parte.write_bytes(lectura.solo_paginas(self.carpeta / "a.pdf", [2, 4]))
        self.assertEqual(lectura.leer(parte, "pdf")[1:], (2, [1]))

    def test_pptx_en_el_orden_de_la_presentacion(self):
        hacer_pptx(self.carpeta / "a.pptx")
        self.assertEqual(lectura.leer(self.carpeta / "a.pptx", "pptx"), ([(1, "Carátula"), (2, "Holgura")], 3, [3]))

    def test_docx_con_y_sin_cortes_de_pagina(self):
        def word(cuerpo):
            hacer_zip(self.carpeta / "a.docx", {"word/document.xml": f"<w:document {W}><w:body>{cuerpo}</w:body></w:document>"})
            return lectura.leer(self.carpeta / "a.docx", "docx")
        uno = "<w:p><w:r><w:t>Uno</w:t></w:r></w:p>"
        tabla = "<w:tbl><w:tr><w:tc><w:p><w:r><w:lastRenderedPageBreak/><w:t>Dos</w:t></w:r></w:p></w:tc></w:tr></w:tbl>"
        self.assertEqual(word(uno + tabla), ([(1, "Uno"), (2, "Dos")], 2, []))
        self.assertEqual(word(uno + uno), ([(None, "Uno\nUno")], None, []))

    def test_archivo_roto(self):
        for formato in lectura.FORMATOS:
            (self.carpeta / "roto").write_bytes(b"esto no es nada")
            with self.assertRaises(lectura.NoSePuedeLeer):
                lectura.leer(self.carpeta / "roto", formato)

    def test_fragmentar_no_mezcla_paginas_ni_pierde_palabras(self):
        largo = " ".join(f"palabra{i}" for i in range(300))
        fragmentos = lectura.fragmentar([(1, "corta"), (2, largo), (3, "a\nb")], 200)
        self.assertEqual(fragmentos[0], (1, "corta"))
        self.assertEqual(fragmentos[-1], (3, "a\nb"))
        self.assertEqual(" ".join(t for n, t in fragmentos if n == 2).split(), largo.split())
        self.assertTrue(all(len(t) <= 200 for _, t in fragmentos))


class Material(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        crear_base(self.carpeta / "p.db")
        self.base = Base(self.carpeta / "p.db")
        self.addCleanup(self.base.con.close)
        self.base._guardar("INSERT INTO materias (id, nombre, color) VALUES (1, 'Gestión', '#fff')")
        self.claude = ClaudeDeMentira()
        self.lector = Lector(self.base, self.carpeta / "material", crear_cliente=lambda: self.claude)
        for donde in ("material", "chat", "preguntas"):
            parche = patch(f"motor.{donde}.emitir")
            parche.start()
            self.addCleanup(parche.stop)

    def agregar(self, nombre, paginas, tipo="academico", materia="Gestión"):
        hacer_pdf(self.carpeta / f"{nombre}.pdf", paginas)
        self.lector.agregar(materia, tipo, self.carpeta / f"{nombre}.pdf")
        return self.base._filas("SELECT max(id) AS id FROM materiales")[0]["id"]

    def cuantos(self, tabla):
        return self.base._filas(f"SELECT count(*) AS n FROM {tabla}")[0]["n"]

    # ---------- archivos ----------

    def test_agregar_copia_y_quitar_borra_solo_la_copia(self):
        i = self.agregar("Parcial 2025", ["Calcular el camino crítico"], "evaluacion")
        m = self.base.material(i)
        self.assertEqual((m["nombre"], m["estado"], m["paginas"], m["faltan"]), ("Parcial 2025", "listo", 1, "[]"))
        self.assertTrue(self.lector.ruta(m).exists())
        self.assertEqual(self.claude.pedidos, [])  # las evaluaciones no proponen términos
        self.lector.quitar(i)
        self.assertFalse(self.lector.ruta(m).exists())
        self.assertTrue((self.carpeta / "Parcial 2025.pdf").exists())
        self.assertEqual(self.cuantos("material_fragmentos"), 0)
        self.assertEqual(self.base.material_con_palabras("camino", "Gestión", "evaluacion", 9), [])

    def test_formato_que_no_se_lee_y_archivo_que_no_esta(self):
        with self.assertRaises(lectura.NoSePuedeLeer):
            self.lector.agregar("Gestión", "academico", Path("viejo.ppt"))
        self.assertEqual(self.cuantos("materiales"), 0)
        self.lector.agregar("Gestión", "academico", self.carpeta / "nada.pdf")
        self.assertEqual(self.base.material(1)["estado"], "error")

    def test_retoma_lo_que_quedo_a_medias(self):
        i = self.agregar("a", ["Un texto cualquiera"])
        self.base._guardar("UPDATE materiales SET estado = 'leyendo', paginas = NULL WHERE id = ?", i)
        self.lector.retomar()
        self.lector.cola.get_nowait()()
        self.assertEqual(self.base.material(i)["estado"], "listo")

    # ---------- escaneadas ----------

    def test_claude_lee_solo_las_que_faltan(self):
        i = self.agregar("a", ["Una página con texto suficiente para leerla", *[FOTO] * 12], "evaluacion")
        self.claude.respuestas = [{"paginas": [{"pagina": n, "texto": f"consigna {n}"} for n in range(1, 11)]}, OSError("sin internet")]
        self.lector.leer_con_claude(i)
        m = self.base.material(i)
        self.assertEqual((m["estado"], json.loads(m["faltan"])), ("listo", [12, 13]))  # lo leído no se pierde ni se paga dos veces
        self.assertIn("sin internet", m["error"])
        self.claude.respuestas = [{"paginas": [{"pagina": 1, "texto": "la doce"}, {"pagina": 2, "texto": ""}]}]
        self.lector.leer_con_claude(i)
        m = self.base.material(i)
        self.assertEqual((m["faltan"], m["error"]), ("[]", None))
        paginas = {f["pagina"]: f["texto"] for f in self.base._filas("SELECT pagina, texto FROM material_fragmentos")}
        self.assertEqual((paginas[2], paginas[12], len(paginas)), ("consigna 1", "la doce", 12))
        self.assertEqual({g["uso"] for g in self.base._filas("SELECT uso FROM gastos")}, {"lectura"})

    def test_el_tope_frena_la_lectura(self):
        i = self.agregar("a", [FOTO], "evaluacion")
        self.base._guardar("INSERT INTO ajustes VALUES ('tope_usd', '0')")
        self.lector.leer_con_claude(i)
        self.assertEqual(self.claude.pedidos, [])
        self.assertIn("tope", self.base.material(i)["error"])

    # ---------- glosario ----------

    def test_sugiere_terminos_que_estan_en_el_material_y_no_se_vieron(self):
        self.base._guardar("INSERT INTO glosario (materia, termino, en_uso) VALUES ('Gestión', 'pert', 1), ('Gestión', 'Gantt', 0)")
        self.claude.respuestas = [{"terminos": ["PERT", "Gantt", "holgura libre", "Inventado", "Holgura  libre"]}]
        self.agregar("a", ["PERT, Gantt y la holgura libre de cada tarea"])
        self.assertEqual([f["termino"] for f in self.base._filas("SELECT termino FROM terminos_sugeridos")], ["holgura libre"])
        self.lector.sugerir_pendientes()
        self.assertEqual(len(self.claude.pedidos), 1)

    def test_sin_clave_las_sugerencias_quedan_para_despues(self):
        self.lector.crear_cliente = lambda: None
        self.agregar("a", ["PERT y nada más que PERT"])
        self.assertEqual(len(self.base.materiales_sin_sugerir()), 1)
        self.claude.respuestas = [{"terminos": ["PERT"]}]
        self.lector.crear_cliente = lambda: self.claude
        self.lector.sugerir_pendientes()
        self.assertEqual(self.cuantos("terminos_sugeridos"), 1)

    def test_el_glosario_es_de_cada_materia_y_la_sigue_si_cambia_de_nombre(self):
        self.base._guardar("INSERT INTO glosario (materia, termino, en_uso) VALUES ('Gestión', 'EDT', 1), ('Gestión', 'no', 0), ('Redes', 'TCP', 1)")
        self.base._guardar("UPDATE materias SET nombre = 'Proyectos' WHERE id = 1")
        self.assertEqual((self.base.glosario("Proyectos"), self.base.glosario("Gestión")), (["EDT"], []))
        self.assertEqual(texto_glosario(["EDT", "PERT"]), "Glosario: EDT, PERT.")
        self.assertIsNone(texto_glosario([]))
        largo = texto_glosario([f"termino{i}" for i in range(200)])
        self.assertLess(len(largo), LETRAS_GLOSARIO + 20)
        self.assertIn("termino0,", largo)

    # ---------- chat y preguntas ----------

    def test_el_chat_usa_y_cita_el_material(self):
        self.agregar("Diapositivas U3", ["La ruta más larga define la duración"])
        self.agregar("Parcial 2025", ["Marcar el camino crítico de la red"], "evaluacion")
        self.agregar("Otra", ["El camino de un paquete"], materia="Redes")
        claude_chat = ClaudeChat()
        chat = Chat(self.base, HuellasDeMentira(), crear_cliente=lambda: claude_chat)
        chat.mirar()
        self.assertEqual(self.base.material_sin_huellas(busqueda.MODELO, 9), [])
        claude_chat.citar = [(0, 0), (1, 0)]
        chat.responder("Gestión", "¿Qué se tomó sobre el camino crítico?")
        titulos = [b["title"] for b in claude_chat.pedidos[0]["messages"][-1]["content"][:-1]]
        self.assertEqual(titulos, ["Material académico: Diapositivas U3, página 1", "Evaluación anterior: Parcial 2025, página 1"])
        [_, respuesta] = self.base._filas("SELECT citas FROM chat_mensajes ORDER BY id")
        self.assertEqual(json.loads(respuesta["citas"]), [{"material_id": 1, "titulo": "Diapositivas U3 · pág. 1"},
                                                         {"material_id": 2, "titulo": "Parcial 2025 · pág. 1"}])
        claude_chat.aprendido["puntos"][0]["fuente"] = 1
        chat._cerrar_y_resumir("Gestión")
        [a] = self.base._filas("SELECT puntos FROM aprendido")
        self.assertEqual(json.loads(a["puntos"])[0]["cita"]["material_id"], 2)

    def test_las_citas_de_archivos_y_clases_conviven(self):
        clases = [{"clase_id": i, "inicio_s": 0.0} for i in range(6)]
        archivos = [{"material_id": i, "titulo": str(i)} for i in (1, 1, 2, 3, 4)]
        self.assertEqual(Chat._elegir_citas(archivos + clases), clases[:2] + [archivos[0], archivos[2], archivos[3]])

    def test_las_preguntas_ven_las_evaluaciones_del_tema(self):
        p = Preguntador(self.base, crear_cliente=lambda: self.claude)
        self.assertEqual(p._evaluaciones("Gestión", "Camino crítico"), [])
        self.agregar("Parcial", ["Carátula", "Marcar el camino crítico"], "evaluacion")
        self.agregar("Apunte", ["camino crítico explicado"])
        self.assertEqual(p._evaluaciones("Gestión", "Camino crítico"), ["Marcar el camino crítico"])
        self.assertEqual(p._evaluaciones("Gestión", "Riesgos"), ["Carátula"])
        contenido = claude.pedido_preguntas("Gestión", None, [(0, "x")], 2, evaluaciones=["Marcar"])["messages"][0]["content"]
        self.assertIn("<evaluaciones>\nMarcar\n</evaluaciones>", contenido)
        self.assertNotIn("evaluaciones", claude.pedido_preguntas("Gestión", None, [(0, "x")], 2)["messages"][0]["content"])


if __name__ == "__main__":
    unittest.main()

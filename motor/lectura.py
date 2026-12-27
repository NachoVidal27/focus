"""Sacar el texto de un PDF, un PowerPoint o un Word, en la PC y sin gastar (decisión 0011).

Todos devuelven lo mismo: [(página, texto)] en orden, cuántas páginas hay y cuáles son solo una imagen.

  - PDF: con PDFium, el lector de PDF de Chrome.
  - PowerPoint y Word: son un ZIP con archivos XML adentro, así que alcanza con lo que trae Python.
"""
import posixpath
import re
import zipfile
from xml.etree import ElementTree

POCAS_LETRAS = 40        # una página con menos texto que esto y tapada por una imagen es un escaneo
MAX_XML = 50_000_000     # un XML más grande que esto no es un apunte: evita que un ZIP tramposo llene la memoria
FORMATOS = ("pdf", "pptx", "docx")

_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"


class NoSePuedeLeer(Exception):
    """El mensaje es para el usuario."""


def leer(ruta, formato, al_avanzar=lambda hechas, total: None):
    """-> ([(página o None, texto)], cantidad de páginas o None, [páginas que son una imagen])"""
    try:
        if formato == "pdf":
            return _pdf(ruta, al_avanzar)
        with zipfile.ZipFile(ruta) as z:
            return _pptx(z) if formato == "pptx" else _docx(z)
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as e:
        raise NoSePuedeLeer("El archivo está dañado o protegido con contraseña.") from e


def _limpiar(texto):
    lineas = (re.sub(r"[ \t\xa0]+", " ", linea).strip() for linea in texto.replace("\r", "\n").split("\n"))
    # los PDF traen caracteres de control y letras partidas a mitad de un emoji, que SQLite no acepta
    return re.sub(r"[\x00-\x09\x0b-\x1f\ud800-\udfff\ufffe\uffff]", "", "\n".join(x for x in lineas if x))


# ---------- PDF ----------

def _pdf(ruta, al_avanzar):
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(str(ruta))
    except pdfium.PdfiumError as e:
        raise NoSePuedeLeer("El PDF está dañado o protegido con contraseña.") from e
    try:
        total, paginas, faltan = len(pdf), [], []
        for n in range(1, total + 1):
            pagina = pdf[n - 1]
            letras = pagina.get_textpage()
            texto = _limpiar(letras.get_text_bounded())
            letras.close()
            if len(texto) < POCAS_LETRAS and _es_imagen(pagina):
                faltan.append(n)
            if texto:
                paginas.append((n, texto))
            pagina.close()
            if n % 25 == 0:
                al_avanzar(n, total)
        return paginas, total, faltan
    finally:
        pdf.close()


def _es_imagen(pagina):
    """¿Las imágenes tapan al menos la mitad de la hoja? Un logo en una carátula no cuenta."""
    from pypdfium2 import raw

    ancho, alto = pagina.get_size()
    tapado = 0
    for o in pagina.get_objects(filter=(raw.FPDF_PAGEOBJ_IMAGE,)):
        x0, y0, x1, y1 = o.get_bounds()
        tapado += max(0, min(x1, ancho) - max(x0, 0)) * max(0, min(y1, alto) - max(y0, 0))
    return tapado >= ancho * alto / 2


def solo_paginas(ruta, numeros):
    """Un PDF nuevo (bytes) con esas páginas: es lo que se le manda a Claude, no el archivo entero."""
    import io

    import pypdfium2 as pdfium

    pdf, nuevo = pdfium.PdfDocument(str(ruta)), pdfium.PdfDocument.new()
    try:
        nuevo.import_pages(pdf, [n - 1 for n in numeros])
        salida = io.BytesIO()
        nuevo.save(salida)
        return salida.getvalue()
    finally:
        nuevo.close()
        pdf.close()


# ---------- PowerPoint y Word ----------

def _xml(z, nombre):
    if z.getinfo(nombre).file_size > MAX_XML:
        raise NoSePuedeLeer("El archivo es demasiado grande para leerlo.")
    raiz = ElementTree.fromstring(z.read(nombre))
    for padre in list(raiz.iter()):  # la versión para programas viejos repite el mismo texto
        for hijo in padre.findall(_FALLBACK):
            padre.remove(hijo)
    return raiz


def _pptx(z):
    rutas = {r.get("Id"): r.get("Target") for r in _xml(z, "ppt/_rels/presentation.xml.rels")}
    paginas, faltan = [], []
    orden = _xml(z, "ppt/presentation.xml").iter(_P + "sldId")  # los números de archivo no siguen el orden
    diapositivas = [posixpath.normpath(posixpath.join("/ppt", rutas[d.get(_R + "id")])).lstrip("/") for d in orden]
    for n, nombre in enumerate(diapositivas, 1):
        hoja = _xml(z, nombre)
        parrafos = ("".join(t.text or "" if t.tag == _A + "t" else " " for t in p.iter() if t.tag in (_A + "t", _A + "br"))
                    for p in hoja.iter(_A + "p"))
        texto = _limpiar("\n".join(parrafos))
        if texto:
            paginas.append((n, texto))
        elif next(hoja.iter(_P + "pic"), None) is not None:
            faltan.append(n)
    return paginas, len(diapositivas), faltan


def _docx(z):
    """Word no guarda las páginas: solo dónde las cortó la última vez que se abrió. Sin esa marca (por
    ejemplo, si lo exportó Google Docs) el texto queda sin número de página, en lugar de uno inventado."""
    cuerpo = _xml(z, "word/document.xml")
    paginas, con_cortes = [""], False
    for e in cuerpo.iter():  # en el orden del documento, también lo que está en tablas y cuadros de texto
        if e.tag == _W + "t":
            paginas[-1] += e.text or ""
        elif e.tag == _W + "p":
            paginas[-1] += "\n"
        elif e.tag in (_W + "tab", _W + "br", _W + "cr"):
            paginas[-1] += " "
        elif e.tag == _W + "lastRenderedPageBreak":
            con_cortes = True
            paginas.append("")
    if not con_cortes:
        texto = _limpiar(paginas[0])
        return ([(None, texto)] if texto else []), None, []
    return [(n, t) for n, x in enumerate(paginas, 1) if (t := _limpiar(x))], len(paginas), []


# ---------- cortar en fragmentos ----------

def fragmentar(paginas, letras):
    """[(página, texto)] -> [(página, texto)] de hasta esas letras. Ninguno mezcla páginas, para poder citarla."""
    fragmentos = []
    for pagina, texto in paginas:
        junto = ""
        for linea in texto.split("\n"):
            for trozo in _partir(linea, letras):
                if junto and len(junto) + len(trozo) >= letras:
                    fragmentos.append((pagina, junto))
                    junto = ""
                junto += ("\n" if junto else "") + trozo
        if junto:
            fragmentos.append((pagina, junto))
    return fragmentos


def _partir(linea, letras):
    while len(linea) > letras:
        corte = linea.rfind(" ", 1, letras)
        corte = corte if corte > 0 else letras
        yield linea[:corte]
        linea = linea[corte:].lstrip()
    if linea:
        yield linea

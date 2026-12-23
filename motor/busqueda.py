"""Encontrar los fragmentos de clase que hablan de lo que se pregunta (decisión 0010).

Se busca de dos formas y se combinan los resultados:
  - Por significado: un modelo chico convierte cada fragmento en una "huella" (embedding), 384 números
    que quedan cerca de los de otro texto que hable de lo mismo, aunque use otras palabras.
  - Por palabras: el buscador de SQLite (FTS5). Acierta donde el significado falla: siglas y nombres propios.

El modelo corre en el procesador, no en la Iris Xe, se carga recién al usarlo y se libera después.
"""
import gc
import logging
import re
import time
import unicodedata

import numpy as np

log = logging.getLogger(__name__)

LETRAS_FRAGMENTO = 900   # alrededor de un minuto de clase
POR_BUSQUEDA = 30        # cuántos candidatos aporta cada forma de buscar
OCIOSO_S = 5 * 60        # sin usarse este tiempo, el modelo se libera
DE_A = 4                 # fragmentos que se calculan juntos: con más, usa más memoria y no va más rápido
MAX_TOKENS = 512

# La revisión va fija: si el autor sube otra versión, las huellas ya guardadas no serían comparables.
MODELO = "multilingual-e5-small"
REPO, REVISION = "intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3"
ARCHIVO = "onnx/model_qint8_avx512_vnni.onnx"
# E5 se entrenó distinguiendo lo que se pregunta de lo que se busca: sin estos prefijos rinde peor
PREFIJO_PREGUNTA, PREFIJO_FRAGMENTO = "query: ", "passage: "


def fragmentar(segmentos):
    """[(segundo, frase)] -> [(inicio_s, fin_s, texto)], sin cortar frases. Cada uno llega hasta donde
    empieza el siguiente; el último, hasta apenas pasada su última frase."""
    fragmentos, inicio, frases = [], None, []
    for segundo, frase in segmentos:
        if frases and sum(map(len, frases)) + len(frase) > LETRAS_FRAGMENTO:
            fragmentos.append((inicio, segundo, " ".join(frases)))
            frases = []
        if not frases:
            inicio = segundo
        frases.append(frase.strip())
    if frases:
        fragmentos.append((inicio, segmentos[-1][0] + 1, " ".join(frases)))
    return fragmentos


class Huellas:
    """El modelo de embeddings. No es para varios hilos a la vez: lo usa solo el del chat."""

    def __init__(self, carpeta):
        self.carpeta = carpeta / MODELO
        self.modelo = None
        self.usado = 0

    def falta_bajar(self):
        return not (self.carpeta / ARCHIVO).exists() or not (self.carpeta / "tokenizer.json").exists()

    def bajar(self):
        from huggingface_hub import hf_hub_download

        for archivo in ("tokenizer.json", ARCHIVO):
            hf_hub_download(REPO, archivo, revision=REVISION, local_dir=self.carpeta)

    def _cargar(self):
        import openvino as ov
        from tokenizers import Tokenizer

        t0 = time.monotonic()
        if self.falta_bajar():
            self.bajar()
        self.tokenizador = Tokenizer.from_file(str(self.carpeta / "tokenizer.json"))
        self.tokenizador.enable_truncation(MAX_TOKENS)
        self.tokenizador.enable_padding(pad_id=1, pad_token="<pad>")
        self.modelo = ov.Core().compile_model(str(self.carpeta / ARCHIVO), "CPU", {"PERFORMANCE_HINT": "LATENCY"})
        self.entradas = {e.any_name for e in self.modelo.inputs}
        log.info("Modelo de búsqueda cargado en %.1f s", time.monotonic() - t0)

    def _calcular(self, textos):
        if self.modelo is None:
            self._cargar()
        partes = []
        for i in range(0, len(textos), DE_A):
            tokens = self.tokenizador.encode_batch(textos[i:i + DE_A])
            mascara = np.array([t.attention_mask for t in tokens], dtype=np.int64)
            datos = {"input_ids": np.array([t.ids for t in tokens], dtype=np.int64), "attention_mask": mascara,
                     "token_type_ids": np.zeros_like(mascara)}
            salida = self.modelo({n: v for n, v in datos.items() if n in self.entradas})[0]
            # el modelo da una huella por palabra: la del texto es el promedio, sin contar el relleno
            suma = (salida * mascara[..., None]).sum(axis=1)
            partes.append(suma / np.linalg.norm(suma, axis=1, keepdims=True))
        self.usado = time.monotonic()
        return np.concatenate(partes).astype(np.float32)

    def de_fragmentos(self, textos):
        return self._calcular([PREFIJO_FRAGMENTO + t for t in textos])

    def de_preguntas(self, textos):
        return self._calcular([PREFIJO_PREGUNTA + t for t in textos])

    def liberar(self, solo_si_ocioso=False):
        if self.modelo is not None and not (solo_si_ocioso and time.monotonic() - self.usado < OCIOSO_S):
            self.modelo = self.tokenizador = None
            gc.collect()
            log.info("Modelo de búsqueda liberado")


# Palabras que están en casi todas las frases: buscarlas solo trae ruido.
_VACIAS = set("""a al algo ante como con cual cuales cuando cuanto de del desde donde dos el ella ellos en entre era es esa
ese eso esta estan estas este esto estos fue ha hace hacen hacer hay la las le les lo los mas me mi muy no nos o para pero
por porque profe profesor que quien se ser si sin sobre son su sus te tema tiene todo tu un una uno y ya clase clases dijo
explica explicame explico vimos what how is are the of and in to a does do did which why when""".split())


def consulta_palabras(pregunta):
    """La pregunta en el idioma de FTS5, o None si no le quedan palabras útiles. A las palabras largas se
    les saca el final, para que "normalizaciones" también encuentre "normalización"."""
    plano = "".join(c for c in unicodedata.normalize("NFD", pregunta.lower()) if not unicodedata.combining(c))
    palabras = dict.fromkeys(p for p in re.findall(r"\w+", plano) if p not in _VACIAS and (len(p) > 1 or p.isdigit()))
    return " OR ".join(f'"{p[:-2]}"*' if len(p) > 6 else f'"{p}"*' if len(p) > 3 else f'"{p}"' for p in palabras) or None


def por_significado(huellas, matriz, ids):
    """Los ids de los fragmentos más parecidos a cada pregunta: una lista por pregunta, la mejor primero.
    Con todas las huellas de largo 1, el parecido (coseno) es una multiplicación: no hace falta un índice."""
    return [[ids[i] for i in np.argsort(-p)[:POR_BUSQUEDA]] for p in huellas @ matriz.T]


def combinar(listas, cuantos):
    """Junta varias listas ordenadas en una (RRF). Los puntajes de cada búsqueda no son comparables, así que
    cuenta el puesto: estar arriba en dos listas vale más que ser primero en una sola."""
    puntos = {}
    for lista in listas:
        for puesto, i in enumerate(lista):
            puntos[i] = puntos.get(i, 0) + 1 / (60 + puesto)
    return sorted(puntos, key=puntos.get, reverse=True)[:cuantos]

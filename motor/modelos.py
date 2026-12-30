"""Los modelos que corren en la PC: cuáles son, si están completos y cómo se bajan.

Vienen de Hugging Face, y es el único lugar del código donde se dice qué archivos lleva cada uno. La revisión va fija:
así todos usan lo mismo que se probó. Si se cambia una, hay que cambiarla también en SETUP.md.

La descarga corre en un hilo propio. Cada archivo se escribe con el nombre "algo.parte" y recién al completarse toma el
suyo: si se corta internet o se cierra Focus, la próxima vez sigue desde donde estaba.
"""
import errno
import hashlib
import http.client
import logging
import os
import shutil
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections import namedtuple

import truststore

from .protocolo import emitir

log = logging.getLogger(__name__)

CHICO, BUSQUEDA, GRANDE = "openvino-small-int8", "multilingual-e5-small", "openvino-large-v3-turbo-int8"
LUGAR_DE_MAS = 1_800_000_000  # lo que tiene que sobrar en el disco: con todo por bajar, se piden 3 GB libres
AVISAR_CADA_S = 0.5
TROZO = 256 * 1024

Modelo = namedtuple("Modelo", "repo revision archivos")

# carpeta: (repo, revisión, {archivo: (tamaño, sha256 si Hugging Face lo publica)}). En el orden en que se bajan: con el
# primero ya se puede empezar una clase.
MODELOS = {
    CHICO: Modelo("OpenVINO/whisper-small-int8-ov", "5b831719e093f86e1970be663e524fe001489f9b", {
        "added_tokens.json": (34604, None),
        "config.json": (1325, None),
        "generation_config.json": (3841, None),
        "merges.txt": (493869, None),
        "normalizer.json": (52666, None),
        "openvino_config.json": (445, None),
        "openvino_decoder_model.bin": (154571955, "836642928d3354f0f239a45a4166bdd42647cc0e085b7e9d85b303d050e55a3b"),
        "openvino_decoder_model.xml": (1092851, None),
        "openvino_detokenizer.bin": (736181, "2542d1fe6c4c5d838e7b7c61b24996b94ae0cb54e64ff6dbaab2b9dd5ddd7ca0"),
        "openvino_detokenizer.xml": (9699, None),
        "openvino_encoder_model.bin": (92204656, "cb4ce5067a24d0edf1f29ce4ed7162958be9c5efa7f4cc357b23aaac224d736e"),
        "openvino_encoder_model.xml": (574964, None),
        "openvino_tokenizer.bin": (1898933, "846f3c65f7a71f120fce7aaaf41b342f0767eb13e3c4e7c2a54f1d49b5c38fda"),
        "openvino_tokenizer.xml": (27011, None),
        "preprocessor_config.json": (356, None),
        "special_tokens_map.json": (2194, None),
        "tokenizer.json": (3930494, None),
        "tokenizer_config.json": (282713, None),
        "vocab.json": (835550, None),
    }),
    BUSQUEDA: Modelo("intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3", {
        "onnx/model_qint8_avx512_vnni.onnx": (118346824, "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88"),
        "tokenizer.json": (17082730, "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
    }),
    GRANDE: Modelo("OpenVINO/whisper-large-v3-turbo-int8-ov", "b568445dd5dc8c695bde596f8acbb4694fd6ba64", {
        "added_tokens.json": (34648, None),
        "config.json": (1192, None),
        "generation_config.json": (3767, None),
        "merges.txt": (493869, None),
        "normalizer.json": (52666, None),
        "openvino_config.json": (622, None),
        "openvino_decoder_model.bin": (172534710, "c064991cbafc4381567d29972b7013dc24026de9c326d03eb1e6e4fc44aa959f"),
        "openvino_decoder_model.xml": (391642, None),
        "openvino_detokenizer.bin": (736198, "f2b3c47825a1089525ff65c0c8e49271e1dee69a401a04fc827ac2de5b7766e4"),
        "openvino_detokenizer.xml": (9779, None),
        "openvino_encoder_model.bin": (645332592, "0590a8f35f96d57801c55990028d917821ac721026e34b7f3f59d7561fc908e6"),
        "openvino_encoder_model.xml": (1518660, None),
        "openvino_tokenizer.bin": (1898973, "adfa3d9a2920d0f314121270a960ab331ec0f05838544bb8ecaaa422282a6fd4"),
        "openvino_tokenizer.xml": (27091, None),
        "preprocessor_config.json": (357, None),
        "special_tokens_map.json": (2186, None),
        "tokenizer.json": (3930645, None),
        "tokenizer_config.json": (282873, None),
        "vocab.json": (835528, None),
    }),
}
TOTAL = sum(t for m in MODELOS.values() for t, _ in m.archivos.values())


def _pesa(ruta):
    try:
        return ruta.stat().st_size
    except OSError:
        return 0


def completo(carpeta, nombre):
    """Que exista la carpeta no alcanza: tienen que estar todos los archivos, con su tamaño."""
    return all(_pesa(carpeta / nombre / a) == t for a, (t, _) in MODELOS[nombre].archivos.items())


class NoSePudoBajar(Exception):
    """codigo: sin_internet, sin_espacio u otro. El mensaje es para el usuario."""

    def __init__(self, codigo, mensaje):
        super().__init__(mensaje)
        self.codigo = codigo


SIN_INTERNET = "No pude conectarme para bajar los modelos. Revisá internet y probá de nuevo: sigue desde donde quedó."


class Descarga:
    INTENTOS = 4      # cortes seguidos, sin avanzar nada, antes de avisar que no hay internet
    ESPERA_S = 2      # y cuánto se espera después de cada uno (la segunda vez, el doble...)

    def __init__(self, carpeta, al_completar=lambda nombre: None, direccion="https://huggingface.co"):
        self.carpeta, self.al_completar, self.direccion = carpeta, al_completar, direccion
        self.candado = threading.Lock()
        self.turno = threading.Lock()  # baja uno solo por vez: la pantalla de instalación o el chat
        self.hilo = None
        self.error = None
        self.ultimo_aviso = 0
        self.certificados = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)  # los revisa Windows (ver telegram.py)

    # ---------- lo que se le pide desde otros hilos ----------

    def pedir(self, accion):
        """accion: estado o bajar"""
        {"estado": self.informar, "bajar": self.bajar}[accion]()

    def bajar(self):
        """Baja todo lo que falte. Si ya está bajando, solo informa cómo va."""
        with self.candado:
            if not self._bajando():  # apretar dos veces no arranca dos descargas
                self.error = None
                self.hilo = threading.Thread(target=self._bajar_todo, daemon=True, name="modelos")
                self.hilo.start()
        self.informar()

    def asegurar(self, nombre):
        """Para el chat: vuelve cuando ese modelo está. Si ya hay una descarga en marcha no arranca otra: falla."""
        if completo(self.carpeta, nombre):
            return
        if not self.turno.acquire(blocking=False):
            raise NoSePudoBajar("otro", "El modelo todavía se está bajando.")
        try:
            self._bajar_modelo(nombre)
        finally:
            self.turno.release()

    def informar(self, **extra):
        completos = [n for n in MODELOS if completo(self.carpeta, n)]
        datos = {"estado": "faltan", "hechos": self.hechos(), "total": TOTAL, "completos": completos}
        if len(completos) == len(MODELOS):
            datos["estado"] = "listos"
        elif self._bajando():
            datos["estado"] = "bajando"
        elif self.error:
            datos.update(estado="error", codigo=self.error.codigo, mensaje=str(self.error))
        self.ultimo_aviso = time.monotonic()
        emitir("modelos", **datos)

    def hechos(self):
        """Cuántos bytes ya están en el disco, contando lo que quedó a medias."""
        suma = 0
        for nombre, modelo in MODELOS.items():
            for archivo, (tamano, _) in modelo.archivos.items():
                ruta = self.carpeta / nombre / archivo
                suma += tamano if _pesa(ruta) == tamano else min(_pesa(_parte(ruta)), tamano)
        return suma

    def necesita(self):
        """Cuántos bytes libres pide en el disco: lo que falta bajar, más un margen."""
        falta = TOTAL - self.hechos()
        return falta + LUGAR_DE_MAS if falta else 0

    def _bajando(self):
        return self.hilo is not None and self.hilo.is_alive() and self.error is None

    # ---------- hilo ----------

    def _bajar_todo(self):
        try:
            with self.turno:
                self._revisar_espacio()
                for nombre in MODELOS:
                    self._bajar_modelo(nombre)
        except NoSePudoBajar as e:
            log.warning("Se cortó la descarga de los modelos (%s): %s", e.codigo, e.__cause__ or e)
            self.error = e
        except Exception as e:
            log.exception("Falló la descarga de los modelos")
            self.error = NoSePudoBajar("otro", f"No pude bajar los modelos: {e}")
        self.informar()

    def _revisar_espacio(self):
        necesita = self.necesita()
        self.carpeta.mkdir(parents=True, exist_ok=True)
        libre = shutil.disk_usage(self.carpeta).free
        if libre < necesita:
            raise NoSePudoBajar("sin_espacio", f"Hacen falta {_gb(necesita)} GB libres en el disco y hay "
                                               f"{_gb(libre)}. Liberá espacio y probá de nuevo.")

    def _bajar_modelo(self, nombre):
        if completo(self.carpeta, nombre):
            return
        for archivo, (tamano, sha256) in MODELOS[nombre].archivos.items():
            self._bajar_archivo(nombre, archivo, tamano, sha256)
        log.info("Modelo %s completo", nombre)
        self.informar()
        self.al_completar(nombre)

    def _bajar_archivo(self, nombre, archivo, tamano, sha256):
        destino = self.carpeta / nombre / archivo
        if _pesa(destino) == tamano:
            return
        modelo, parte = MODELOS[nombre], _parte(destino)
        url = f"{self.direccion}/{modelo.repo}/resolve/{modelo.revision}/{archivo}"
        destino.parent.mkdir(parents=True, exist_ok=True)
        cortes = 0
        while (desde := _pesa(parte)) != tamano:
            try:
                self._seguir(url, parte, desde, tamano)
            except (OSError, http.client.HTTPException) as e:  # la red; lo del disco ya viene como NoSePudoBajar
                servidor = isinstance(e, urllib.error.HTTPError)
                if servidor and e.code < 500 and e.code != 429:
                    parte.unlink(missing_ok=True)
                    raise NoSePudoBajar("otro", f"Hugging Face no entregó un archivo de los modelos (error {e.code}).") from e
                cortes = 1 if _pesa(parte) > desde else cortes + 1
                if cortes >= self.INTENTOS:
                    if servidor:
                        raise NoSePudoBajar("otro", "Hugging Face, de donde se bajan los modelos, no está respondiendo. "
                                                    "Probá de nuevo en un rato.") from e
                    raise NoSePudoBajar("sin_internet", SIN_INTERNET) from e
                time.sleep(self.ESPERA_S * cortes)
        if sha256 and _huella(parte) != sha256:
            parte.unlink()
            raise NoSePudoBajar("otro", "Un archivo de los modelos llegó dañado. Probá de nuevo: se vuelve a bajar solo ese.")
        with _disco():
            os.replace(parte, destino)

    def _seguir(self, url, parte, desde, tamano):
        """Baja lo que falta de un archivo. Si se corta, lo que llegó queda en el disco."""
        pedido = urllib.request.Request(url, headers={"User-Agent": "Focus", **({"Range": f"bytes={desde}-"} if desde else {})})
        with urllib.request.urlopen(pedido, timeout=30, context=self.certificados) as r:
            seguir = desde and r.status == 206  # si no respetó el pedido, manda el archivo desde el principio
            with _disco():
                f = open(parte, "ab" if seguir else "wb", buffering=0)
            with f:
                van = desde if seguir else 0
                while trozo := r.read(TROZO):
                    van += len(trozo)
                    if van > tamano:
                        break
                    with _disco():
                        while trozo:  # sin buffer, puede escribir solo una parte
                            trozo = trozo[f.write(trozo):]
                    if time.monotonic() - self.ultimo_aviso >= AVISAR_CADA_S:
                        self.informar()
        if van > tamano:
            parte.unlink(missing_ok=True)
            raise NoSePudoBajar("otro", "Un archivo de los modelos no es el esperado. Probá de nuevo.")
        if van < tamano:
            raise ConnectionError("se cortó la descarga")


class _disco:
    """Un error al escribir no es un problema de internet: se avisa distinto y no se reintenta."""

    def __enter__(self):
        pass

    def __exit__(self, _tipo, e, _donde):
        if isinstance(e, OSError):
            if e.errno == errno.ENOSPC:
                raise NoSePudoBajar("sin_espacio", "Se llenó el disco mientras bajaba los modelos. Liberá espacio y probá de nuevo.") from e
            raise NoSePudoBajar("otro", f"No pude guardar los modelos en el disco: {e.strerror}.") from e


def _parte(ruta):
    return ruta.with_name(ruta.name + ".parte")


def _huella(ruta):
    with open(ruta, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def _gb(b):
    return f"{b / 1e9:.1f}".replace(".", ",")

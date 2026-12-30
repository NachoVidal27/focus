"""La conexión con el bot de Telegram (decisión 0009), en un hilo propio.

El bot vive en la nube (carpeta nube/) para funcionar con la PC apagada. Cada tanto, y cuando algo cambia,
este hilo le sube lo pendiente y baja lo que se respondió:

  - sube, por materia, UNA pregunta de cada clase de hoy o de ayer, y las fechas de las entregas. Nunca la transcripción.
  - baja las respuestas y se las pasa a la app, que es quien escribe la tabla "respuestas" (decisión 0003). En el
    pedido siguiente se confirma cuáles ya están guardadas, y la nube las borra.

La nube reconoce a este Focus por una clave al azar, guardada en el Administrador de credenciales de Windows.
"""
import json
import logging
import os
import queue
import re
import secrets
import ssl
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import date, datetime, timedelta
from pathlib import Path

import keyring
import truststore

from . import claude
from .protocolo import emitir

log = logging.getLogger(__name__)
CADA_S = 600           # cada cuánto se sincroniza aunque no cambie nada
MIRAR_CONEXION_S = 3   # mientras se espera que confirme en Telegram
HORA = "09:00"         # a qué hora llega la pregunta si no se eligió otra (la app usa la misma)
DIAS_AVISO = [3, 1]    # los mismos de fechas.ts
MAX_ENUNCIADO, MAX_OPCION, MAX_EXPLICACION = 300, 100, 200  # límites de los quiz de Telegram

_PUBLICADO = Path(__file__).parent.parent / "nube" / "publicado.json"  # lo escribe "npm run publicar"
_SERVICIO, _USUARIO = claude.SERVICIO, "clave-telegram"


class SinConexion(Exception):
    """No hay internet o la nube no contesta: se reintenta solo."""


class Desconocido(Exception):
    """La nube no reconoce a este Focus: se desconectó, o se bloqueó el bot."""


def direccion_de_la_nube():
    if d := os.environ.get("FOCUS_NUBE"):  # para desarrollo
        return d
    try:
        return json.loads(_PUBLICADO.read_text(encoding="utf-8"))["direccion"]
    except FileNotFoundError:
        return None


class Nube:
    def __init__(self, direccion):
        self.direccion = direccion
        # Que los certificados los revise Windows, como hace un navegador. Python solo mira los que Windows ya bajó, y
        # puede rechazar un sitio válido. truststore viene con la librería de Claude, que hace lo mismo.
        self.certificados = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    def pedir(self, ruta, clave, datos=None):
        pedido = urllib.request.Request(
            f"{self.direccion}/{ruta}", json.dumps(datos or {}).encode(), method="POST",
            # Cloudflare suele rechazar el nombre que Python usa por defecto
            headers={"Authorization": f"Bearer {clave}", "Content-Type": "application/json", "User-Agent": "Focus"})
        try:
            with urllib.request.urlopen(pedido, timeout=20, context=self.certificados) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 401:
                raise Desconocido() from None
            try:
                mensaje = json.load(e)["error"]
            except (ValueError, KeyError, TypeError):
                mensaje = f"El servicio de Telegram de Focus devolvió un error ({e.code})."
            raise SinConexion(mensaje) from None
        except (OSError, ValueError) as e:
            motivo = getattr(e, "reason", None) or e
            log.warning("No pude llegar a %s: %r", self.direccion, motivo)
            raise SinConexion(f"No pude conectarme con el servicio de Telegram de Focus. Motivo: {motivo}") from None


def enlace_de(bot, codigo):
    """El enlace se arma acá, y no se usa el que manda la nube: en Windows webbrowser abre cualquier cosa, también
    archivos y programas. Así, aunque la nube fallara, lo único que se puede abrir es un chat de Telegram."""
    if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", str(bot)) or not re.fullmatch(r"[0-9a-f]{16}", str(codigo)):
        raise SinConexion("El servicio de Telegram de Focus mandó una respuesta que no se entiende.")
    return f"https://t.me/{bot}?start={codigo}"


def recortar(texto, maximo):
    """Las oraciones enteras que entren; si no entra ni la primera, se corta en una palabra."""
    if len(texto) <= maximo:
        return texto
    corte = max(texto.rfind(s, 0, maximo) for s in (". ", "? ", "! "))
    return texto[:corte + 1] if corte > 0 else texto[:maximo - 1].rsplit(" ", 1)[0] + "…"


def entra_en_un_quiz(p):
    return len(p["enunciado"]) <= MAX_ENUNCIADO and all(len(o) <= MAX_OPCION for o in json.loads(p["opciones"]))


def _dias(texto):
    dias = {int(d) for d in (texto or "").split(",") if d.strip().isdigit()}
    return sorted((d for d in dias if 0 < d <= 60), reverse=True) or DIAS_AVISO


def clave_de(p):
    """El id solo no alcanza: SQLite puede reusar el de una pregunta borrada."""
    return f"{p['id']}|{p['creada']}"


class Telegram(threading.Thread):
    def __init__(self, base, nube=None):
        super().__init__(daemon=True, name="telegram")
        self.base = base
        direccion = direccion_de_la_nube()
        self.nube = nube or (Nube(direccion) if direccion else None)
        self.cola = queue.Queue()
        self.esperando_hasta = 0   # hasta cuándo sirve el enlace que se abrió para conectar
        self.sin_pregunta = set()  # respuestas de preguntas que ya no existen: se confirman para que la nube las borre
        self.ultimo = {"estado": "sin_conectar"}

    # ---------- lo que se le pide desde otros hilos ----------

    def pedir(self, accion):
        """accion: estado, conectar, desconectar o sincronizar"""
        self.cola.put({"estado": self.informar, "conectar": self.conectar, "desconectar": self.desconectar,
                       "sincronizar": self.sincronizar}[accion])

    # ---------- hilo ----------

    def run(self):
        while True:
            try:
                tarea = self.cola.get(timeout=MIRAR_CONEXION_S if self.esperando_hasta else CADA_S)
            except queue.Empty:
                tarea = self.sincronizar
            try:
                tarea()
            except Exception as e:
                log.exception("Falló la conexión con Telegram")
                self._estado(self.ultimo["estado"], mensaje=str(e))

    def _estado(self, estado, **datos):
        self.ultimo = {"estado": estado, **datos}
        emitir("telegram", **self.ultimo)

    def informar(self):
        """Lo pide la app al abrirse. Si hay cuenta, se comprueba con la nube."""
        if self.nube is None:
            self._estado("no_disponible")
        elif self.esperando_hasta:
            emitir("telegram", **self.ultimo)
        elif keyring.get_password(_SERVICIO, _USUARIO):
            self.ultimo = {"estado": "sin_conectar"}  # así, si está conectado, cuenta como novedad y se le avisa a la app
            self.sincronizar()
        else:
            self._estado("sin_conectar")

    def conectar(self):
        if self.nube is None:
            return self._estado("no_disponible")
        clave = keyring.get_password(_SERVICIO, _USUARIO)
        if not clave:
            clave = secrets.token_urlsafe(32)
            keyring.set_password(_SERVICIO, _USUARIO, clave)
        try:
            c = self.nube.pedir("conectar", clave)
            enlace = enlace_de(c.get("bot"), c.get("codigo"))
        except (SinConexion, Desconocido) as e:
            return self._estado("sin_conectar", mensaje=str(e) or "No se pudo conectar. Probá de nuevo.")
        self.esperando_hasta = time.monotonic() + c["vence_en_s"]
        self._estado("esperando", bot=c["bot"], codigo=c["codigo"])
        webbrowser.open(enlace)

    def desconectar(self):
        self.esperando_hasta = 0
        clave = keyring.get_password(_SERVICIO, _USUARIO)
        if clave and self.nube:
            try:
                self.nube.pedir("desconectar", clave)
            except Desconocido:
                pass
            except SinConexion as e:  # sin borrar la clave: si no, lo de la nube quedaría sin dueño
                return self._estado(self.ultimo["estado"], mensaje=str(e))
            keyring.delete_password(_SERVICIO, _USUARIO)
        self._estado("sin_conectar")

    def sincronizar(self):
        clave = keyring.get_password(_SERVICIO, _USUARIO) if self.nube else None
        if not clave:
            return
        recibidas = [clave_de(p) for p in self.base.respondidas_en_telegram()] + sorted(self.sin_pregunta)
        try:
            r = self.nube.pedir("sincronizar", clave, {**self.pendiente(), "recibidas": recibidas})
        except SinConexion as e:
            if self.esperando_hasta and time.monotonic() > self.esperando_hasta:
                self.esperando_hasta = 0
                self._estado("sin_conectar", mensaje=str(e))
            elif self.ultimo["estado"] == "sin_conectar":  # recién se abre Focus: hay cuenta, aunque no se pudo comprobar
                self._estado("conectado", mensaje=str(e))
            log.warning("Sin sincronizar con Telegram: %s", e)
            return
        except Desconocido:
            self.esperando_hasta = 0
            keyring.delete_password(_SERVICIO, _USUARIO)
            return self._estado("sin_conectar", mensaje="Se cortó la conexión con Telegram. Volvé a conectarlo para seguir recibiendo mensajes.")
        if not r["conectado"]:
            if not self.esperando_hasta or time.monotonic() > self.esperando_hasta:  # nunca abrió el enlace: se empieza de nuevo
                self.esperando_hasta = 0
                keyring.delete_password(_SERVICIO, _USUARIO)
                self._estado("sin_conectar")
            return
        self.esperando_hasta = 0
        if self.ultimo != {"estado": "conectado"}:
            self._estado("conectado")
        self.sin_pregunta.clear()
        self._pasar_respuestas(r["respuestas"])

    # ---------- qué se sube ----------

    def pendiente(self, ahora=None):
        ahora = ahora or datetime.now().astimezone()
        ajustes = self.base.ajustes()
        return {"hora": ajustes.get("telegram_hora", HORA),
                "desfase_min": int(ahora.utcoffset().total_seconds() // 60),
                "preguntas": self.elegir_preguntas(ahora.date()),
                "eventos": [{"clave": f"{e['id']}|{e['creado']}", "titulo": e["titulo"][:200], "materia": (e["materia"] or "")[:200],
                             "fecha": e["fecha"], "hora": e["hora"], "dias": _dias(ajustes.get("aviso_dias"))}
                            for e in self.base.eventos_desde(ahora.date().isoformat())]}

    def elegir_preguntas(self, hoy: date):
        """Una por materia y por día de clase. La base ya las da ordenadas: primero lo marcado para repasar."""
        elegidas = {}
        for p in self.base.candidatas_telegram((hoy - timedelta(days=1)).isoformat()):
            if (p["dia"], p["materia"]) not in elegidas and entra_en_un_quiz(p):
                elegidas[p["dia"], p["materia"]] = {
                    "dia": p["dia"], "materia": p["materia"], "clave": clave_de(p), "enunciado": p["enunciado"],
                    "opciones": json.loads(p["opciones"]), "correcta": p["correcta"],
                    "explicacion": recortar(p["explicacion"], MAX_EXPLICACION)}
        return list(elegidas.values())

    # ---------- qué se baja ----------

    def _pasar_respuestas(self, respuestas):
        nuevas = []
        for r in respuestas:
            pregunta = self.base.pregunta(int(r["clave"].split("|")[0]))
            if pregunta is None or clave_de(pregunta) != r["clave"]:
                self.sin_pregunta.add(r["clave"])
                continue
            nuevas.append({"pregunta_id": pregunta["id"], "elegida": r["elegida"],
                           "acierto": r["elegida"] == pregunta["correcta"],
                           "fecha": datetime.fromtimestamp(r["respondida"]).astimezone().isoformat(timespec="seconds")})
        if nuevas:
            emitir("respuestas_telegram", respuestas=nuevas)

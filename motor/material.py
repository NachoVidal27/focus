"""El material de cada materia, en un hilo propio (decisión 0011).

  - Al agregar un archivo guarda una copia, saca el texto en la PC y lo corta en fragmentos para el chat.
  - Las páginas que son una imagen quedan anotadas. Las lee Haiku, solo si el usuario lo pide.
  - Del material académico, Haiku propone términos para el glosario. El usuario acepta o descarta cada uno.

Las huellas de los fragmentos las calcula el hilo del chat, que es el dueño del modelo de búsqueda.
"""
import json
import logging
import os
import queue
import shutil
import threading
import time
from pathlib import Path

import anthropic

from . import claude, lectura
from .busqueda import LETRAS_FRAGMENTO
from .protocolo import emitir
from .resumen import TopeAlcanzado, cobro, frenar_si_pasa

log = logging.getLogger(__name__)
TIPOS = ("evaluacion", "academico")
POR_PEDIDO = 10               # páginas que se le mandan juntas a Claude
MAX_PDF = 20 * 1024 * 1024    # la API acepta pedidos de hasta 32 MB, y en base64 el archivo crece un tercio
LETRAS_TERMINOS = 40_000      # cuánto se lee de cada archivo para proponer términos
MIRAR_CADA_S = 30
REINTENTAR_S = 10 * 60


class Lector(threading.Thread):
    def __init__(self, base, carpeta, crear_cliente=claude.crear_cliente):
        super().__init__(daemon=True, name="lector")
        self.base, self.carpeta, self.crear_cliente = base, Path(carpeta), crear_cliente
        self.cola = queue.Queue()
        self.sugerir_no_antes = 0

    # ---------- lo que se le pide desde otros hilos ----------

    def pedir(self, orden):
        accion = orden.get("accion")
        if accion == "agregar":
            for ruta in orden["rutas"]:
                self.cola.put(lambda ruta=Path(ruta): self.agregar(orden["materia"], orden["tipo"], ruta))
        elif accion == "abrir":
            self.abrir(orden["id"])
        elif accion in ("quitar", "leer"):
            self.cola.put(lambda: (self.quitar if accion == "quitar" else self.leer_con_claude)(orden["id"]))
        else:
            raise ValueError(f"Acción desconocida: {accion}")

    # ---------- hilo ----------

    def run(self):
        self.retomar()
        while True:
            try:
                tarea = self.cola.get(timeout=MIRAR_CADA_S)
            except queue.Empty:
                tarea = self.sugerir_pendientes
            try:
                tarea()
            except Exception as e:
                log.exception("Falló una tarea del material")
                emitir("error", mensaje=str(e))

    def retomar(self):
        """La app se cerró leyendo: lo que se lee en la PC se vuelve a leer; lo de Claude se pide de nuevo a mano."""
        for m in self.base.materiales_leyendo():
            if m["paginas"] is not None:
                self.base.estado_material(m["id"], "listo")
            elif m["archivo"]:
                self.cola.put(lambda i=m["id"]: self._leer(i))
            else:
                self.base.estado_material(m["id"], "error", "Focus se cerró antes de copiar el archivo. Agregalo de nuevo.")

    def _avisar(self, material, **extra):
        emitir("material", materia=material["materia"], id=material["id"], **extra)

    def ruta(self, material):
        return self.carpeta / material["archivo"]

    # ---------- agregar, abrir y quitar ----------

    def agregar(self, materia, tipo, origen):
        formato = origen.suffix.lower().lstrip(".")
        if tipo not in TIPOS:
            raise ValueError(f"Tipo de material desconocido: {tipo}")
        if formato not in lectura.FORMATOS:
            raise lectura.NoSePuedeLeer(f"No puedo leer “{origen.name}”: tiene que ser PDF, PowerPoint (.pptx) o Word (.docx).")
        i = self.base.crear_material(materia, tipo, origen.stem, formato)
        self._avisar(self.base.material(i))
        try:
            self.carpeta.mkdir(parents=True, exist_ok=True)
            archivo = f"{i}.{formato}"  # el nombre original queda en la base: acá podría repetirse
            shutil.copyfile(origen, self.carpeta / archivo)
            self.base.archivo_de_material(i, archivo)
        except OSError as e:
            log.warning("No pude copiar un archivo: %s", e)
            self.base.estado_material(i, "error", "No pude copiar el archivo. Fijate si sigue en su lugar y agregalo de nuevo.")
            self._avisar(self.base.material(i))
            return
        self._leer(i)

    def _leer(self, i):
        m = self.base.material(i)
        if m is None:
            return
        try:
            paginas, total, faltan = lectura.leer(
                self.ruta(m), m["formato"], lambda hechas, total: self._avisar(m, hechas=hechas, total=total))
            self.base.guardar_lectura(i, total, faltan, lectura.fragmentar(paginas, LETRAS_FRAGMENTO))
            if not paginas and not faltan:
                self.base.estado_material(i, "listo", "No encontré texto en este archivo.")
        except Exception as e:
            log.warning("No pude leer el material %s: %s", i, e)
            self.base.estado_material(i, "error", str(e) if isinstance(e, lectura.NoSePuedeLeer) else "No pude leer este archivo.")
        self._avisar(m)
        self.sugerir_pendientes()

    def abrir(self, i):
        m = self.base.material(i)
        if m is None or not m["archivo"] or not self.ruta(m).exists():
            raise RuntimeError("Ese archivo ya no está en Focus.")
        os.startfile(self.ruta(m))  # solo Windows: lo abre con el programa de siempre

    def quitar(self, i):
        m = self.base.material(i)
        if m is None:
            return
        if m["archivo"]:
            try:
                self.ruta(m).unlink(missing_ok=True)
            except PermissionError:
                raise RuntimeError(f"“{m['nombre']}” está abierto en otro programa. Cerralo y volvé a quitarlo.") from None
        self.base.borrar_material(i)
        self._avisar(m)

    # ---------- páginas escaneadas ----------

    def _cliente(self):
        cliente = self.crear_cliente()
        if cliente is None:
            raise claude.SinClave()
        return cliente

    def leer_con_claude(self, i):
        """De a pocas páginas, y cada tanda se guarda: si algo falla, al reintentar se piden solo las que faltan."""
        m = self.base.material(i)
        faltan = json.loads(m["faltan"]) if m else []
        if not faltan or m["formato"] != "pdf" or m["estado"] != "listo":
            return
        total, error = len(faltan), None
        self.base.estado_material(i, "leyendo")
        self._avisar(m, hechas=0, total=total)
        try:
            cliente = self._cliente()
            frenar_si_pasa(self.base, claude.estimar_lectura(total))
            for desde in range(0, total, POR_PEDIDO):
                self._tanda(cliente, i, self.ruta(m), json.loads(m["faltan"])[desde:desde + POR_PEDIDO], faltan)
                self._avisar(m, hechas=min(desde + POR_PEDIDO, total), total=total)
            if faltan:
                error = "Claude no devolvió todas las páginas. Probá de nuevo."
        except Exception as e:
            log.warning("No pude leer con Claude el material %s: %s", i, e)
            error = claude.explicar(e)
        self.base.estado_material(i, "listo", error)
        self._avisar(m)
        self.sugerir_pendientes()

    def _tanda(self, cliente, i, ruta, numeros, faltan):
        """Saca de faltan las páginas que se leyeron."""
        pdf = lectura.solo_paginas(ruta, numeros)
        if len(pdf) > MAX_PDF:
            if len(numeros) == 1:
                raise claude.RespuestaInvalida(f"La página {numeros[0]} pesa demasiado para mandarla a Claude.")
            medio = len(numeros) // 2
            self._tanda(cliente, i, ruta, numeros[:medio], faltan)
            self._tanda(cliente, i, ruta, numeros[medio:], faltan)
            return
        mensaje = cliente.messages.create(**claude.pedido_lectura(pdf, len(numeros)))
        self.base.anotar_gasto(None, "lectura", *cobro(mensaje, claude.HAIKU))
        leidas = claude.leer_lectura(mensaje, numeros)
        faltan[:] = [n for n in faltan if n not in leidas]
        con_texto = [(n, t) for n, t in sorted(leidas.items()) if t]
        self.base.guardar_leidas(i, [n for n, _ in con_texto], faltan, lectura.fragmentar(con_texto, LETRAS_FRAGMENTO))

    # ---------- términos para el glosario ----------

    def sugerir_pendientes(self):
        """Sin clave, sin internet o con el tope alcanzado no pasa nada: se vuelve a probar más tarde."""
        if time.monotonic() < self.sugerir_no_antes or not (materiales := self.base.materiales_sin_sugerir()):
            return
        cliente = self.crear_cliente()
        if cliente is None:
            return
        for m in materiales:
            try:
                self._sugerir(cliente, m)
            except (TopeAlcanzado, anthropic.APIError) as e:
                log.warning("Sugerencias para después: %s", claude.explicar(e))
                self.sugerir_no_antes = time.monotonic() + REINTENTAR_S
                return
            except Exception as e:  # una respuesta mala: no se paga otra vez por lo mismo
                log.warning("Material %s sin sugerencias: %s", m["id"], e)
                if self.base.material(m["id"]):
                    self.base.guardar_sugeridos(m["id"], [])

    def _sugerir(self, cliente, m):
        textos = self.base.textos_de_material(m["id"])
        # de un libro se toman partes salteadas, para cubrirlo entero
        salto = max(1, -(-sum(map(len, textos)) // LETRAS_TERMINOS))
        texto, vistos = "\n".join(textos[::salto]), self.base.terminos_vistos(m["materia"])
        pedido = claude.pedido_terminos(m["materia"], texto, vistos)
        frenar_si_pasa(self.base, claude.estimar(pedido))
        mensaje = cliente.messages.create(**pedido)
        self.base.anotar_gasto(None, "glosario", *cobro(mensaje, claude.HAIKU))
        self.base.guardar_sugeridos(m["id"], claude.leer_terminos(mensaje, texto, vistos))
        self._avisar(m)

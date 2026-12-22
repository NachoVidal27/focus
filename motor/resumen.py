"""El resumen de cada clase, en un hilo propio: hablar con Claude no puede frenar la captura de audio.

  1. Haiku detecta los temas. Va siempre directo: cuesta décimas de centavo y así se espera un solo lote.
  2. Sonnet resume cada tema: por Batch (mitad de precio, se consulta cada minuto) o directo si es express.

Cada paso se guarda al terminar. Si algo falla o se cierra la app, al reintentar se pide solo lo que
falta: no se vuelve a pagar un tema ya resumido.
"""
import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic

from . import claude
from .protocolo import emitir

log = logging.getLogger(__name__)
CADA_S = 60  # cada cuánto se pregunta si terminó un lote


class TopeAlcanzado(Exception):
    pass


def frenar_si_pasa(base, estimado):
    """El tope mensual cuenta lo gastado, lo reservado por lotes en camino y lo que se está por pedir."""
    gastado, tope = base.gasto_del_mes(), base.tope_usd()
    if gastado + estimado > tope:
        raise TopeAlcanzado(f"Este paso costaría hasta US$ {estimado:.2f} y ya usaste o reservaste "
                            f"US$ {gastado:.2f} de los US$ {tope:.2f} del mes. Para seguir, ampliá el tope.")


def cobro(mensaje, modelo, lote=False):
    entrada, salida = mensaje.usage.input_tokens, mensaje.usage.output_tokens
    return modelo, entrada, salida, claude.costo(modelo, entrada, salida, lote)


class Resumidor(threading.Thread):
    def __init__(self, base, crear_cliente=claude.crear_cliente, al_tener_temas=None):
        super().__init__(daemon=True, name="resumidor")
        self.base, self.crear_cliente = base, crear_cliente
        self.cola = queue.Queue()
        self.al_tener_temas = al_tener_temas  # a quién avisarle: con los temas ya se pueden crear las preguntas

    # ---------- lo que se le pide desde otros hilos ----------

    def pedir(self, clase_id, express=False):
        self.cola.put(lambda: self._resumir_y_avisar(clase_id, express))

    def clase_lista(self, clase_id):
        """Al terminar la transcripción final: el resumen sale solo, si ya hay una clave cargada."""
        self.cola.put(lambda: self.crear_cliente() and self._resumir_y_avisar(clase_id, express=False))

    def cargar_clave(self, clave):
        self.cola.put(lambda: self._cargar_clave(clave))

    def informar_clave(self):
        self.cola.put(lambda: emitir("clave", estado="guardada" if claude.leer_clave() else "falta"))

    # ---------- hilo ----------

    def run(self):
        for clase_id, modo in self.base.resumenes_interrumpidos():
            self.pedir(clase_id, modo == "express")
        proxima = 0
        while True:
            try:
                tarea = self.cola.get(timeout=max(0, proxima - time.monotonic()))
            except queue.Empty:
                tarea, proxima = self.revisar_lotes, time.monotonic() + CADA_S
            try:
                tarea()
            except Exception:
                log.exception("Falló una tarea del resumidor")

    def _cargar_clave(self, clave):
        try:
            self.crear_cliente(clave).models.list(limit=1)  # no gasta: solo comprueba que la clave sirva
            claude.guardar_clave(clave)
            emitir("clave", estado="guardada")
        except Exception as e:
            log.warning("No se guardó la clave: %s", type(e).__name__)
            emitir("clave", estado="rechazada", mensaje=claude.explicar(e))

    # ---------- resumir una clase ----------

    def _estado(self, clase_id, modo, estado, error=None):
        self.base.estado_resumen(clase_id, modo, estado, error)
        emitir("resumen", clase_id=clase_id, estado=estado)

    def _resumir_y_avisar(self, clase_id, express):
        self.resumir(clase_id, express)
        if self.al_tener_temas and self.base.temas(clase_id):
            self.al_tener_temas(clase_id)

    def resumir(self, clase_id, express):
        modo = "express" if express else "lote"
        try:
            cliente = self.crear_cliente()
            if cliente is None:
                raise claude.SinClave()
            self.revisar_lotes()  # puede que el lote anterior ya haya terminado
            if abiertos := self.base.lotes_abiertos(clase_id):
                if not express:
                    return
                for lote in abiertos:
                    self._cancelar(cliente, lote["id"])
            self._estado(clase_id, modo, "procesando")
            segmentos = self.base.transcripcion_final(clase_id)
            if not segmentos:
                raise claude.RespuestaInvalida("Esta clase no tiene una transcripción final para resumir.")
            materia = self.base.materia(clase_id)
            if not self.base.temas(clase_id):
                self._detectar_temas(cliente, clase_id, materia, segmentos)
            pedidos = self._pedidos_que_faltan(clase_id, materia, segmentos)
            if pedidos and not express:
                self._enviar_lote(cliente, clase_id, pedidos)
                return
            if pedidos:
                self._express(cliente, clase_id, pedidos)
            self._cerrar(clase_id, modo)
        except TopeAlcanzado as e:
            self._estado(clase_id, modo, "frenado", str(e))
        except Exception as e:
            log.exception("Falló el resumen de la clase %s", clase_id)
            self._estado(clase_id, modo, "error", claude.explicar(e))

    def _cerrar(self, clase_id, modo):
        fallados = [t for t in self.base.temas(clase_id) if t["es_contenido"] and not t["resumen"]]
        if fallados:
            self._estado(clase_id, modo, "error",
                         f"Temas que quedaron sin resumir: {len(fallados)}. {fallados[0]['error']}")
        else:
            self._estado(clase_id, modo, "listo")
            temas, usd = self.base.temas(clase_id), self.base.gasto_de_clase(clase_id)
            log.info("===== RESUMEN COMPLETO: %s · temas: %d · costo: US$ %.2f =====",
                     self.base.materia(clase_id) or "Sin materia", sum(t["es_contenido"] for t in temas), usd)

    def _detectar_temas(self, cliente, clase_id, materia, segmentos):
        dia = self.base.dia_de_clase(clase_id)
        pedido = claude.pedido_temas(materia, segmentos, dia)
        frenar_si_pasa(self.base, claude.estimar(pedido))
        mensaje = cliente.messages.create(**pedido)
        self.base.anotar_gasto(clase_id, "temas", *cobro(mensaje, claude.HAIKU))
        fechas = claude.leer_fechas(mensaje, segmentos, dia)
        self.base.guardar_temas(clase_id, claude.leer_temas(mensaje, segmentos), fechas)
        if fechas:
            emitir("fechas", clase_id=clase_id, cantidad=len(fechas))

    @staticmethod
    def _tramo(tema, segmentos):
        return [s for s in segmentos if s[0] >= tema["inicio_s"] and (tema["fin_s"] is None or s[0] < tema["fin_s"])]

    def _pedidos_que_faltan(self, clase_id, materia, segmentos):
        """-> {id del tema: (pedido para Sonnet, tramo de la transcripción)}"""
        temas = [t for t in self.base.temas(clase_id) if t["es_contenido"]]
        titulos = [t["titulo"] for t in temas]
        pedidos = {}
        for t in temas:
            if not t["resumen"]:
                tramo = self._tramo(t, segmentos)
                pedidos[t["id"]] = (claude.pedido_resumen(materia, t["titulo"], titulos, tramo), tramo)
        return pedidos

    def _guardar_tema(self, tema_id, mensaje, tramo):
        try:
            self.base.guardar_resumen(tema_id, claude.leer_resumen(mensaje, tramo))
        except Exception as e:  # una respuesta mala no puede tirar abajo las demás
            self.base.fallar_tema(tema_id, str(e))

    # ---------- express: directo, precio completo ----------

    def _express(self, cliente, clase_id, pedidos):
        frenar_si_pasa(self.base, sum(claude.estimar(p) for p, _ in pedidos.values()))

        def uno(tema_id):
            pedido, tramo = pedidos[tema_id]
            try:
                mensaje = cliente.messages.create(**pedido)
            except anthropic.APIError as e:
                self.base.fallar_tema(tema_id, claude.explicar(e))
                return
            self.base.anotar_gasto(clase_id, "resumen", *cobro(mensaje, claude.SONNET))
            self._guardar_tema(tema_id, mensaje, tramo)
            emitir("resumen", clase_id=clase_id, estado="procesando")  # la app va mostrando cada tema

        with ThreadPoolExecutor(4) as varios:
            list(varios.map(uno, pedidos))

    # ---------- lote: mitad de precio, sin apuro ----------

    def _enviar_lote(self, cliente, clase_id, pedidos):
        estimado = sum(claude.estimar(p, lote=True) for p, _ in pedidos.values())
        frenar_si_pasa(self.base, estimado)
        lote = cliente.messages.batches.create(
            requests=[{"custom_id": f"tema-{i}", "params": p} for i, (p, _) in pedidos.items()])
        self.base.abrir_lote(lote.id, clase_id, estimado)
        self._estado(clase_id, "lote", "en_lote")

    def _cancelar(self, cliente, lote_id):
        try:
            cliente.messages.batches.cancel(lote_id)
        except anthropic.APIStatusError as e:
            log.warning("No se pudo cancelar el lote %s: %s", lote_id, e.message)
        # se sigue consultando: lo que haya alcanzado a hacerse se cobra y hay que anotarlo
        self.base.marcar_lote(lote_id, "cancelado")

    def revisar_lotes(self):
        lotes = self.base.lotes_abiertos()
        cliente = self.crear_cliente() if lotes else None
        if cliente is None:
            return
        for lote in lotes:
            try:
                self._revisar(cliente, lote)
            except anthropic.NotFoundError:
                # pasa si se cambió la clave por la de otra cuenta, que no ve los lotes de la anterior
                self.base.marcar_lote(lote["id"], "cerrado")
                if lote["clase_id"] and lote["estado"] == "abierto":
                    self._estado(lote["clase_id"], "lote", "error",
                                 "Claude ya no encuentra este pedido. Volvé a pedir el resumen.")
            except anthropic.APIError as e:
                log.warning("No pude consultar el lote %s: %s", lote["id"], claude.explicar(e))  # se reintenta

    def _revisar(self, cliente, lote):
        if cliente.messages.batches.retrieve(lote["id"]).processing_status != "ended":
            return
        resultados = list(cliente.messages.batches.results(lote["id"]))
        clase_id = lote["clase_id"]
        if lote["estado"] == "abierto" and clase_id is not None:
            # primero los resúmenes y al final el cierre: si se corta en el medio, se repite sin costo
            segmentos = self.base.transcripcion_final(clase_id)
            temas = {f"tema-{t['id']}": t for t in self.base.temas(clase_id)}
            for r in resultados:
                tema = temas[r.custom_id]
                if r.result.type == "succeeded":
                    self._guardar_tema(tema["id"], r.result.message, self._tramo(tema, segmentos))
                else:
                    log.warning("Tema %s: %s", tema["id"], r.result)
                    self.base.fallar_tema(tema["id"], "Claude no llegó a procesarlo.")
        self.base.cerrar_lote(lote["id"], clase_id, [
            cobro(r.result.message, claude.SONNET, lote=True) for r in resultados if r.result.type == "succeeded"])
        if lote["estado"] == "abierto" and clase_id is not None:
            self._cerrar(clase_id, "lote")

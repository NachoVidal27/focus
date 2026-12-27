"""Las preguntas de opción múltiple, en un hilo propio (decisión 0008). Las escribe Haiku.

  - En vivo, si el usuario las activa: cada X minutos de clase lee lo último que se dijo y arma 2.
  - Al terminar, cuando ya hay temas: primero compara las de vivo con la transcripción final, porque
    salieron de la rápida, y después crea unas 4 por tema para el cuestionario.

Si en un tramo no hay contenido de estudio no se pregunta nada: el relleno da preguntas malas.
"""
import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import anthropic

from . import busqueda, claude
from .protocolo import emitir
from .resumen import TopeAlcanzado, cobro, frenar_si_pasa

log = logging.getLogger(__name__)
POR_TEMA = 4
POR_AVISO = 2
MIRAR_CADA_S = 5      # cada cuánto se mira si ya toca preguntar
REINTENTAR_S = 60     # espera después de un error pasajero (internet, Claude saturado)
EVALUACIONES = 3      # fragmentos de parciales anteriores que ve Claude, como ejemplo de estilo (decisión 0011)
MINIMO_LETRAS = 600   # menos que esto (~1 minuto de voz) no da para preguntar: ni se le pide a Claude


class Preguntador(threading.Thread):
    def __init__(self, base, crear_cliente=claude.crear_cliente, al_cambiar=lambda: None):
        """al_cambiar: se llama cuando hay preguntas nuevas o corregidas (para mandarlas a Telegram)."""
        super().__init__(daemon=True, name="preguntador")
        self.al_cambiar = al_cambiar
        self.base, self.crear_cliente = base, crear_cliente
        self.cola = queue.Queue()
        self.sesion = None       # la clase con preguntas activadas, o None
        self.cada_s = 0
        self.hasta = {}          # clase -> segundo hasta el que ya se preguntó, para no repetir al reactivar
        self.no_antes = 0        # después de un error, no reintentar hasta este momento

    # ---------- lo que se le pide desde otros hilos ----------

    def pedir(self, clase_id, mas=False):
        self.cola.put(lambda: self.preparar(clase_id, mas))

    def activar(self, sesion, cada_min):
        self.cada_s, self.sesion, self.no_antes = cada_min * 60, sesion, 0
        emitir("preguntas_vivo", clase_id=sesion.clase_id, activas=True)

    def desactivar(self, mensaje=None):
        sesion, self.sesion = self.sesion, None
        if sesion:
            emitir("preguntas_vivo", clase_id=sesion.clase_id, activas=False, mensaje=mensaje)

    def activas_en(self, clase_id):
        sesion = self.sesion
        return sesion is not None and sesion.clase_id == clase_id

    # ---------- hilo ----------

    def run(self):
        for clase_id in self.base.cuestionarios_interrumpidos():
            self.pedir(clase_id)
        while True:
            try:
                tarea = self.cola.get(timeout=MIRAR_CADA_S)
            except queue.Empty:
                tarea = self.mirar_clase
            try:
                tarea()
            except Exception:
                log.exception("Falló una tarea del preguntador")

    def _pedir_a_claude(self, cliente, clase_id, pedido):
        mensaje = cliente.messages.create(**pedido)
        self.base.anotar_gasto(clase_id, "preguntas", *cobro(mensaje, claude.HAIKU))
        return mensaje

    def _gustos(self, materia):
        return {"gustaron": self.base.votadas(materia, 1), "no_gustaron": self.base.votadas(materia, -1)}

    def _evaluaciones(self, materia, tema=None):
        """Lo que se tomó sobre ese tema o, si no hay nada, el principio de las últimas evaluaciones. Se busca
        solo por palabras: el modelo de búsqueda es del hilo del chat, y durante una clase no se carga."""
        consulta = busqueda.consulta_palabras(tema) if tema else None
        ids = self.base.material_con_palabras(consulta, materia, "evaluacion", EVALUACIONES) if consulta else []
        ids = ids or self.base.primeros_de_evaluaciones(materia, EVALUACIONES)
        return [f["texto"] for f in self.base.fragmentos_de_material(ids)] if ids else []

    # ---------- durante la clase ----------

    def mirar_clase(self):
        """El reloj es el de lo transcripto: en una pausa o un silencio no avanza, y no se pregunta."""
        sesion = self.sesion
        if sesion is None or time.monotonic() < self.no_antes:
            return
        if not sesion.grabando:  # terminó la clase: la próxima arranca con las preguntas apagadas
            self.sesion = None
            return
        clase_id, desde = sesion.clase_id, self.hasta.get(sesion.clase_id, 0)
        frases = self.base.frases_en_vivo(clase_id, desde)
        if not frases or frases[-1][0] - desde < self.cada_s:
            return
        ahora = frases[-1][0]
        tramo = [f for f in frases if f[0] >= ahora - self.cada_s]  # solo lo último, aunque se activen tarde
        try:
            preguntas = self._en_vivo(clase_id, tramo)
        except (TopeAlcanzado, claude.SinClave, anthropic.AuthenticationError, anthropic.PermissionDeniedError) as e:
            if self.sesion is sesion:
                self.desactivar(claude.explicar(e))
            return
        except anthropic.APIError as e:
            log.warning("No pude pedir preguntas en vivo: %s", claude.explicar(e))
            self.no_antes = time.monotonic() + REINTENTAR_S
            return
        except Exception as e:  # una respuesta mala: se sigue con el próximo tramo
            log.warning("Preguntas en vivo descartadas: %s", e)
            preguntas = []
        self.hasta[clase_id] = ahora
        if preguntas:
            self.base.guardar_preguntas(clase_id, None, "vivo", "sin_revisar", preguntas)
            if self.sesion is sesion:  # si las apagaron mientras Claude contestaba, quedan para el cuestionario
                emitir("preguntas", clase_id=clase_id, cantidad=len(preguntas))

    def _en_vivo(self, clase_id, tramo):
        if sum(len(t) for _, t in tramo) < MINIMO_LETRAS:
            return []
        cliente = self.crear_cliente()
        if cliente is None:
            raise claude.SinClave()
        materia = self.base.materia(clase_id)
        hechas = [p["enunciado"] for p in self.base.preguntas(clase_id)]
        pedido = claude.pedido_preguntas(materia, None, tramo, POR_AVISO, hechas, **self._gustos(materia),
                                         evaluaciones=self._evaluaciones(materia))
        frenar_si_pasa(self.base, claude.estimar(pedido))
        return claude.leer_preguntas(self._pedir_a_claude(cliente, clase_id, pedido), tramo, POR_AVISO)

    # ---------- al terminar la clase ----------

    def _estado(self, clase_id, estado, error=None):
        self.base.estado_cuestionario(clase_id, estado, error)
        emitir("cuestionario", clase_id=clase_id, estado=estado)
        if estado != "procesando":
            self.al_cambiar()

    def preparar(self, clase_id, mas=False):
        """Cada tema se guarda al terminar: si algo falla, al reintentar se pide solo lo que falta."""
        try:
            temas = [t for t in self.base.temas(clase_id) if t["es_contenido"]]
            previas = self.base.preguntas(clase_id)
            con_preguntas = {p["tema_id"] for p in previas if p["origen"] == "clase"}
            faltan = temas if mas else [t for t in temas if t["id"] not in con_preguntas]
            sin_revisar = [p for p in previas if p["estado"] == "sin_revisar"]
            if not faltan and not sin_revisar:
                self._estado(clase_id, "listo")
                return
            self._estado(clase_id, "procesando")
            cliente = self.crear_cliente()
            if cliente is None:
                raise claude.SinClave()
            materia = self.base.materia(clase_id)
            segmentos = self.base.transcripcion_final(clase_id)
            if sin_revisar:
                self._revisar(cliente, clase_id, materia, segmentos, sin_revisar)
            fallas = self._crear(cliente, clase_id, materia, segmentos, faltan)
            if fallas:
                self._estado(clase_id, "error", f"Temas que quedaron sin preguntas: {len(fallas)}. {fallas[0]}")
            else:
                self._estado(clase_id, "listo")
        except TopeAlcanzado as e:
            self._estado(clase_id, "frenado", str(e))
        except Exception as e:
            log.exception("Fallaron las preguntas de la clase %s", clase_id)
            self._estado(clase_id, "error", claude.explicar(e))

    def _revisar(self, cliente, clase_id, materia, segmentos, preguntas):
        pedido = claude.pedido_revision(materia, segmentos, preguntas)
        frenar_si_pasa(self.base, claude.estimar(pedido))
        mensaje = self._pedir_a_claude(cliente, clase_id, pedido)
        self.base.aplicar_revision(clase_id, *claude.leer_revision(mensaje, segmentos, preguntas))

    def _crear(self, cliente, clase_id, materia, segmentos, temas):
        """-> los errores, uno por cada tema que no se pudo."""
        previas, gustos, pedidos = self.base.preguntas(clase_id), self._gustos(materia), []
        for t in temas:
            tramo = [s for s in segmentos if s[0] >= t["inicio_s"] and (t["fin_s"] is None or s[0] < t["fin_s"])]
            hechas = [p["enunciado"] for p in previas if p["tema_id"] == t["id"]]
            pedidos.append((t["id"], tramo, claude.pedido_preguntas(
                materia, t["titulo"], tramo, POR_TEMA, hechas, **gustos, evaluaciones=self._evaluaciones(materia, t["titulo"]))))
        frenar_si_pasa(self.base, sum(claude.estimar(p) for *_, p in pedidos))

        def uno(datos):
            tema_id, tramo, pedido = datos
            try:
                mensaje = self._pedir_a_claude(cliente, clase_id, pedido)
                self.base.guardar_preguntas(clase_id, tema_id, "clase", "vigente",
                                            claude.leer_preguntas(mensaje, tramo, POR_TEMA))
            except Exception as e:  # un tema que falla no puede tirar abajo los demás
                log.warning("Tema %s sin preguntas: %s", tema_id, e)
                return claude.explicar(e)

        with ThreadPoolExecutor(4) as varios:
            return [e for e in varios.map(uno, pedidos) if e]

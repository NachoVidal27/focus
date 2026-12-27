"""El chat de la biblioteca, en un hilo propio (decisión 0010). Responde Haiku.

  - Al terminar cada clase, corta la transcripción final en fragmentos y calcula sus huellas.
  - También calcula las huellas del material que subió el usuario (decisión 0011).
  - Con cada pregunta, busca los fragmentos que hablan de eso y le manda a Claude solo esos (RAG).
  - Al cerrar una conversación guarda lo que se aprendió y borra los mensajes.

Mientras se graba una clase no hace nada: la memoria es para Zoom y Whisper. Lo pendiente sigue después.
"""
import json
import logging
import queue
import threading
import time
from datetime import datetime, timedelta

import numpy as np

from . import busqueda, claude
from .protocolo import emitir
from .resumen import TopeAlcanzado, cobro, frenar_si_pasa

log = logging.getLogger(__name__)
MIRAR_CADA_S = 5
FRAGMENTOS = 8               # cuántos de las clases se le mandan a Claude
DE_MATERIAL = 4              # y cuántos, además, de cada tipo de material
HUELLAS_POR_VEZ = 32         # un libro se prepara de a poco, para no hacer esperar a una pregunta
RECORDAR = 6                 # mensajes anteriores que ve: tres idas y vueltas
CERRAR_A_LOS_MIN = 30        # una conversación quieta se da por terminada
REINTENTAR_S = 10 * 60       # si falló bajar el modelo o resumir una conversación
JUNTAR_S = 90                # dos citas de la misma clase a menos de esto son el mismo momento
MAX_CITAS = 5
MAX_CITAS_MATERIAL = 3       # de esas 5, para que las clases no tapen a los archivos ni al revés


def _dia(clase):
    d = datetime.fromisoformat(clase["inicio"])
    return f"{claude._DIAS[d.weekday()]} {d.day}/{d.month}"


def _minuto(s):
    s = int(s)
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}" if s >= 3600 else f"{s // 60}:{s % 60:02}"


class Chat(threading.Thread):
    def __init__(self, base, huellas, grabando=lambda: False, crear_cliente=claude.crear_cliente):
        """grabando: dice si hay una clase en curso."""
        super().__init__(daemon=True, name="chat")
        self.base, self.huellas, self.grabando, self.crear_cliente = base, huellas, grabando, crear_cliente
        self.cola = queue.Queue()
        self.modelo_no_antes = self.resumir_no_antes = 0

    # ---------- lo que se le pide desde otros hilos ----------

    def preguntar(self, materia, pregunta, clase_id=None):
        self.cola.put(lambda: self.responder(materia, pregunta, clase_id))

    def nueva(self, materia):
        self.cola.put(lambda: self._cerrar_y_resumir(materia))

    def empieza_clase(self):
        """Deja la memoria libre para la clase y cierra las conversaciones."""
        self.cola.put(self._soltar_todo)

    # ---------- hilo ----------

    def run(self):
        while True:
            try:
                tarea = self.cola.get(timeout=MIRAR_CADA_S)
            except queue.Empty:
                tarea = self.mirar
            try:
                tarea()
            except Exception:
                log.exception("Falló una tarea del chat")

    def mirar(self):
        """Cuando nadie pregunta: lo pendiente, de a una cosa por vez para no hacer esperar a una pregunta."""
        if self.grabando():
            self.huellas.liberar()
            return
        self.huellas.liberar(solo_si_ocioso=True)
        self.base.cerrar_chats_quietos(datetime.now().astimezone() - timedelta(minutes=CERRAR_A_LOS_MIN))
        if self.base.chats_por_resumir() and time.monotonic() >= self.resumir_no_antes:
            self.resumir_cerradas()
        elif pendientes := self.base.clases_sin_huellas(busqueda.MODELO):
            self.preparar_clase(pendientes[0])
        elif time.monotonic() >= self.modelo_no_antes:
            while self.cola.empty() and not self.grabando() and self.preparar_material():
                pass

    def _soltar_todo(self):
        self.huellas.liberar()
        self.base.cerrar_chats()

    # ---------- preparar las clases ----------

    def preparar_clase(self, clase_id):
        """Fragmentos y huellas de una clase. False si las huellas quedaron para después."""
        fragmentos = self.base.fragmentos(clase_id)
        if not fragmentos:
            self.base.guardar_fragmentos(clase_id, busqueda.fragmentar(self.base.transcripcion_final(clase_id)))
            fragmentos = self.base.fragmentos(clase_id)
        if time.monotonic() < self.modelo_no_antes:
            return False
        try:
            t0 = time.monotonic()
            calculadas = self.huellas.de_fragmentos([f["texto"] for f in fragmentos])
        except Exception as e:  # sin internet para bajar el modelo, por ejemplo: se busca solo por palabras
            log.warning("No pude calcular las huellas de la clase %s: %s", clase_id, e)
            self.modelo_no_antes = time.monotonic() + REINTENTAR_S
            return False
        self.base.guardar_huellas(busqueda.MODELO, [(f["id"], h.tobytes()) for f, h in zip(fragmentos, calculadas)])
        log.info("Clase %s lista para el chat: %d fragmentos en %.1f s", clase_id, len(fragmentos), time.monotonic() - t0)
        return True

    def preparar_material(self):
        """Las huellas de una tanda de fragmentos. False si no queda nada, o si hay que esperar."""
        fragmentos = self.base.material_sin_huellas(busqueda.MODELO, HUELLAS_POR_VEZ)
        if not fragmentos:
            return False
        try:
            calculadas = self.huellas.de_fragmentos([f["texto"] for f in fragmentos])
        except Exception as e:
            log.warning("No pude calcular las huellas del material: %s", e)
            self.modelo_no_antes = time.monotonic() + REINTENTAR_S
            return False
        self.base.guardar_huellas_material(busqueda.MODELO, [(f["id"], h.tobytes()) for f, h in zip(fragmentos, calculadas)])
        return True

    # ---------- buscar ----------

    def buscar(self, materia, preguntas, clase_id=None):
        """-> ids de los fragmentos que mejor responden, combinando las dos búsquedas."""
        return self._buscar(preguntas, FRAGMENTOS, self.base.huellas(busqueda.MODELO, materia, clase_id),
                            lambda consulta: self.base.fragmentos_con_palabras(consulta, materia, clase_id, busqueda.POR_BUSQUEDA))

    def buscar_material(self, materia, preguntas):
        """-> ids. Cada tipo se busca aparte: si compitieran con las clases, que suelen explicar el tema con más
        palabras, "¿qué se tomó sobre esto?" casi nunca encontraría el parcial."""
        return [i for tipo in ("academico", "evaluacion") for i in self._buscar(
            preguntas, DE_MATERIAL, self.base.huellas_material(busqueda.MODELO, materia, tipo),
            lambda consulta: self.base.material_con_palabras(consulta, materia, tipo, busqueda.POR_BUSQUEDA))]

    def _buscar(self, preguntas, cuantos, filas, con_palabras):
        """filas: las huellas entre las que se busca. con_palabras: consulta -> ids, el mejor primero."""
        listas = [con_palabras(consulta) for p in preguntas if (consulta := busqueda.consulta_palabras(p))]
        if filas:
            try:
                matriz = np.frombuffer(b"".join(f["huella"] for f in filas), dtype=np.float32).reshape(len(filas), -1)
                listas += busqueda.por_significado(self.huellas.de_preguntas(preguntas), matriz, [f["id"] for f in filas])
            except Exception as e:
                log.warning("Busco solo por palabras: %s", e)
        return busqueda.combinar(listas, cuantos)

    def _fuentes_material(self, ids):
        """Igual que _fuentes, con una fuente por página. El título va en la cita: sigue sirviendo si se quita el archivo."""
        paginas = {}
        for f in self.base.fragmentos_de_material(ids) if ids else []:
            paginas.setdefault((f["material_id"], f["pagina"]), (f, []))[1].append(f["texto"])
        fuentes, citas = [], []
        for (material_id, pagina), (f, textos) in paginas.items():
            corto, largo = ("diap.", "diapositiva") if f["formato"] == "pptx" else ("pág.", "página")
            tipo = "Evaluación anterior" if f["tipo"] == "evaluacion" else "Material académico"
            fuentes.append((f"{tipo}: {f['nombre']}" + (f", {largo} {pagina}" if pagina else ""), textos))
            cita = {"material_id": material_id, "titulo": f["nombre"] + (f" · {corto} {pagina}" if pagina else "")}
            citas.append([cita] * len(textos))
        return fuentes, citas

    def _fuentes(self, materia, ids, solo_clase):
        """-> ([(titulo, [texto])], [[cita]]): lo que lee Claude y, en las mismas posiciones, adónde lleva cada cita."""
        numeradas = {c["id"]: (n, c) for n, c in enumerate(self.base.clases_de(materia), 1)}
        temas = {i: self.base.temas(i) for i in numeradas}
        indice, citas_indice = [], []
        for i, (n, c) in numeradas.items():
            titulos = [t["titulo"] for t in temas[i] if t["es_contenido"]]
            if titulos and solo_clase in (None, i):
                indice.append(f"Clase {n}, {_dia(c)}: {'; '.join(titulos)}")
                citas_indice.append({"clase_id": i, "inicio_s": None})
        fuentes, citas = ([("Índice de las clases y sus temas", indice)], [citas_indice]) if indice else ([], [])

        juntos = []  # los fragmentos seguidos de una clase van en uno solo
        for clase, inicio, fin in self.base.tramos(ids) if ids else []:
            if juntos and juntos[-1][0] == clase and juntos[-1][2] == inicio:
                juntos[-1][2] = fin
            else:
                juntos.append([clase, inicio, fin])
        for clase, inicio, fin in juntos:
            n, c = numeradas[clase]
            frases = [s for s in self.base.transcripcion_final(clase) if inicio <= s[0] < fin and s[1].strip()]
            tema = next((t["titulo"] for t in reversed(temas[clase]) if t["inicio_s"] <= inicio), None)
            fuentes.append((f"Clase {n}, {_dia(c)}, minuto {_minuto(inicio)}" + (f", tema: {tema}" if tema else ""),
                            [texto for _, texto in frases]))
            citas.append([{"clase_id": clase, "inicio_s": s} for s, _ in frases])
        return fuentes, citas

    # ---------- responder ----------

    def responder(self, materia, pregunta, clase_id=None):
        def avisar(estado, **extra):
            emitir("chat", materia=materia, estado=estado, **extra)

        try:
            if self.grabando():
                avisar("error", mensaje="El chat vuelve cuando termine la clase.")
                return
            cliente = self.crear_cliente()
            if cliente is None:
                raise claude.SinClave()
            for i in self.base.clases_sin_huellas(busqueda.MODELO, materia):
                avisar("preparando")
                self.preparar_clase(i)
            avisar("buscando")
            chat_id = self.base.chat_abierto(materia)
            historia = [(m["rol"], m["texto"]) for m in self.base.mensajes(chat_id)][-RECORDAR:] if chat_id else []
            # "¿y un ejemplo?" no dice de qué: se busca también junto con la pregunta anterior
            anterior = next((t for rol, t in reversed(historia) if rol == "user"), None)
            preguntas = [pregunta, *([f"{anterior} {pregunta}"] if anterior else [])]
            fuentes, citas = self._fuentes(materia, self.buscar(materia, preguntas, clase_id), clase_id)
            if clase_id is None:
                del_material, citas_material = self._fuentes_material(self.buscar_material(materia, preguntas))
                fuentes, citas = fuentes + del_material, citas + citas_material
            if not fuentes:
                avisar("error", mensaje="Todavía no hay transcripciones finales ni material para buscar.")
                return
            pedido = claude.pedido_chat(materia, fuentes, historia, pregunta)
            frenar_si_pasa(self.base, claude.estimar(pedido))
            with cliente.messages.stream(**pedido) as respuesta:
                for trozo in respuesta.text_stream:
                    avisar("escribiendo", trozo=trozo)
                mensaje = respuesta.get_final_message()
            self.base.anotar_gasto(None, "chat", *cobro(mensaje, claude.HAIKU))
            texto, citadas = claude.leer_chat(mensaje)
            elegidas = self._elegir_citas([citas[f][b] for f, b in citadas])
            self.base.guardar_intercambio(materia, pregunta, texto, elegidas)
            avisar("listo", texto=texto, citas=elegidas)
        except TopeAlcanzado as e:
            avisar("error", mensaje=str(e))
        except Exception as e:
            log.exception("Falló una respuesta del chat")
            avisar("error", mensaje=claude.explicar(e))

    @staticmethod
    def _elegir_citas(citas):
        """Claude cita frase por frase: varias seguidas son un solo botón, que lleva a la primera. La cita al
        índice, que es a la clase entera, sobra si ya hay otra de esa clase. Las de archivos van al final."""
        material = []
        for c in citas:
            if "material_id" in c and c not in material:
                material.append(c)
        material = material[:MAX_CITAS_MATERIAL]
        elegidas = []
        for c in sorted((c for c in citas if "clase_id" in c), key=lambda c: (c["clase_id"], c["inicio_s"] is None, c["inicio_s"] or 0)):
            previa = elegidas[-1] if elegidas and elegidas[-1]["clase_id"] == c["clase_id"] else None
            if previa is None or (c["inicio_s"] is not None and c["inicio_s"] - previa["inicio_s"] > JUNTAR_S):
                elegidas.append(c)
        return elegidas[:MAX_CITAS - len(material)] + material

    # ---------- lo aprendido ----------

    def _cerrar_y_resumir(self, materia):
        self.base.cerrar_chats(materia)
        self.resumir_cerradas()

    def resumir_cerradas(self):
        """La conversación se borra recién cuando lo aprendido está guardado: si algo falla, se reintenta."""
        for chat in self.base.chats_por_resumir():
            materia = chat["materia"]
            try:
                cliente = self.crear_cliente()
                if cliente is None:
                    raise claude.SinClave()
                emitir("aprendido", materia=materia, estado="resumiendo")
                mensajes = self.base.mensajes(chat["id"])
                numeros = {c["id"]: n for n, c in enumerate(self.base.clases_de(materia), 1)}
                fuentes = [c for m in mensajes for c in json.loads(m["citas"]) if "material_id" in c or c["clase_id"] in numeros]
                rotulos = [c["titulo"] if "material_id" in c else f"Clase {numeros[c['clase_id']]}" + ("" if c["inicio_s"] is None else f", minuto {_minuto(c['inicio_s'])}")
                           for c in fuentes]
                pedido = claude.pedido_aprendido(materia, [(m["rol"], m["texto"] + self._usadas(m, fuentes)) for m in mensajes], rotulos)
                frenar_si_pasa(self.base, claude.estimar(pedido))
                mensaje = cliente.messages.create(**pedido)
                self.base.anotar_gasto(None, "aprendido", *cobro(mensaje, claude.HAIKU))
                datos = claude.leer_json(mensaje)
                puntos = [{"texto": p["texto"].strip(), "cita": fuentes[p["fuente"]] if 0 <= p["fuente"] < len(fuentes) else None}
                          for p in datos["puntos"] if p["texto"].strip()]
                self.base.guardar_aprendido(chat["id"], materia, datos["titulo"].strip(), puntos)
                emitir("aprendido", materia=materia, estado="listo")
            except Exception as e:
                log.warning("No pude resumir la conversación %s: %s", chat["id"], e)
                self.resumir_no_antes = time.monotonic() + REINTENTAR_S
                emitir("aprendido", materia=materia, estado="pendiente", mensaje=claude.explicar(e))
                return

    @staticmethod
    def _usadas(mensaje, fuentes):
        """Las fuentes de esa respuesta, para que cada idea quede con la suya."""
        numeros = [str(fuentes.index(c)) for c in json.loads(mensaje["citas"]) if c in fuentes]
        return f" (fuentes: {', '.join(f'[{n}]' for n in numeros)})" if numeros else ""

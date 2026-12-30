"""Acceso del motor a la base SQLite (decisión 0003).

El motor solo ESCRIBE sus tablas: transcripciones, segmentos, pausas, resumenes, temas, lotes, gastos,
preguntas, cuestionarios, fragmentos, chats, chat_mensajes, aprendido, materiales, material_fragmentos y terminos_sugeridos.
Las demás (clases, marcas, ajustes, respuestas, votos, glosario...) las escribe la app.
La estructura (db/migraciones) la aplica la app al arrancar; el motor solo se conecta.
"""
import json
import math
import sqlite3
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

MIGRACIONES = Path(__file__).parent.parent / "db" / "migraciones"
TABLAS = {"clases", "transcripciones", "segmentos", "marcas", "pausas", "ajustes", "resumenes", "temas", "lotes", "gastos",
          "preguntas", "cuestionarios", "respuestas", "votos", "materias", "eventos",
          "fragmentos", "chats", "chat_mensajes", "aprendido", "materiales", "material_fragmentos", "terminos_sugeridos",
          "glosario"}
TOPE_USD = 5.0  # tope mensual si el usuario no eligió otro (la app usa el mismo valor en base.ts)
SIN_TOPE = "sin"  # lo que guarda la app en 'tope_usd' cuando el usuario no quiere un tope


def ahora():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def crear_base(ruta):
    """Solo para desarrollo y pruebas sin la app: aplica las migraciones a mano."""
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ruta)
    for sql in sorted(MIGRACIONES.glob("*.sql")):
        con.executescript(sql.read_text(encoding="utf-8"))
    con.close()


class Base:
    def __init__(self, ruta):
        # isolation_level=None: cada orden se guarda al instante, salvo dentro de "with self._todo_o_nada()"
        self.con = sqlite3.connect(ruta, check_same_thread=False, isolation_level=None)
        self.con.row_factory = sqlite3.Row
        self.candado = threading.Lock()
        # WAL: la app puede leer mientras el motor escribe, sin bloquearse
        self.con.execute("PRAGMA journal_mode=WAL")
        self.con.execute("PRAGMA busy_timeout=5000")  # si la app está escribiendo, esperar hasta 5 s
        self.con.execute("PRAGMA foreign_keys=ON")
        hay = {f["name"] for f in self.con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if faltan := TABLAS - hay:
            raise RuntimeError(f"A la base le faltan tablas ({', '.join(sorted(faltan))}). "
                               "Las crea la app al arrancar; en desarrollo usá --crear-base.")

    @contextmanager
    def _todo_o_nada(self):
        """Varias escrituras juntas: si una falla, no queda ninguna."""
        with self.candado:
            self.con.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.con.execute("COMMIT")
            except Exception:
                self.con.execute("ROLLBACK")
                raise

    def _filas(self, sql, *datos):
        with self.candado:
            return self.con.execute(sql, datos).fetchall()

    def _guardar(self, sql, *datos):
        with self.candado:
            self.con.execute(sql, datos)

    def existe_clase(self, clase_id):
        with self.candado:
            return self.con.execute("SELECT 1 FROM clases WHERE id = ?", (clase_id,)).fetchone() is not None

    def estado(self, clase_id, estado, audio=None, duracion_s=None, error=None):
        with self.candado:
            self.con.execute(
                """INSERT INTO transcripciones (clase_id, estado, audio, duracion_s, error, actualizado)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (clase_id) DO UPDATE SET
                     estado = excluded.estado,
                     audio = coalesce(excluded.audio, audio),
                     duracion_s = coalesce(excluded.duracion_s, duracion_s),
                     error = excluded.error,
                     actualizado = excluded.actualizado""",
                (clase_id, estado, audio, duracion_s, error, ahora()))

    def agregar_segmentos(self, clase_id, pasada, filas):
        """filas: [(segundo de inicio, texto)]"""
        with self.candado:
            self.con.executemany(
                "INSERT INTO segmentos (clase_id, pasada, inicio_s, texto) VALUES (?, ?, ?, ?)",
                [(clase_id, pasada, s, t) for s, t in filas])

    def abrir_pausa(self, clase_id, inicio_s):
        self._guardar("INSERT INTO pausas (clase_id, inicio_s) VALUES (?, ?)", clase_id, inicio_s)

    def cerrar_pausa(self, clase_id, fin_s):
        self._guardar("UPDATE pausas SET fin_s = ? WHERE clase_id = ? AND fin_s IS NULL", fin_s, clase_id)

    def descartar_pausa(self, clase_id):
        self._guardar("DELETE FROM pausas WHERE clase_id = ? AND fin_s IS NULL", clase_id)

    def reemplazar_final(self, clase_id, filas):
        """Guarda la transcripción final de una vez: o queda toda, o no queda nada."""
        with self._todo_o_nada():
            self.con.execute("DELETE FROM segmentos WHERE clase_id = ? AND pasada = 'final'", (clase_id,))
            self.con.execute("DELETE FROM fragmentos WHERE clase_id = ?", (clase_id,))  # eran del texto anterior
            self.con.executemany(
                "INSERT INTO segmentos (clase_id, pasada, inicio_s, texto) VALUES (?, 'final', ?, ?)",
                [(clase_id, s, t) for s, t in filas])

    def pendientes(self):
        """Clases sin transcripción final que todavía tienen el audio: la app se cerró grabando o
        procesando, o falló algo (si era un error del código y ya se corrigió, se vuelve a intentar)."""
        with self.candado:
            filas = self.con.execute(
                "SELECT clase_id, audio FROM transcripciones WHERE estado IN ('grabando', 'procesando', 'error')"
            ).fetchall()
        return [(f["clase_id"], Path(f["audio"])) for f in filas if f["audio"] and Path(f["audio"]).exists()]

    def audios_sin_transcribir(self):
        """Los WAV que no se pueden borrar todavía. Los de una clase con error sí: ya se intentó."""
        return {Path(f["audio"]) for f in self._filas(
            "SELECT audio FROM transcripciones WHERE estado IN ('grabando', 'procesando') AND audio IS NOT NULL")}

    # ---------- resúmenes (decisión 0004) ----------

    def materia(self, clase_id):
        return self._filas("SELECT materia FROM clases WHERE id = ?", clase_id)[0]["materia"]

    def idioma(self, clase_id):
        """'es' o 'en': lo eligió la app al crear la clase (decisión 0007)."""
        return self._filas("SELECT idioma FROM clases WHERE id = ?", clase_id)[0]["idioma"]

    def dia_de_clase(self, clase_id):
        """La fecha (date) en que se dio la clase, en hora local."""
        inicio = self._filas("SELECT inicio FROM clases WHERE id = ?", clase_id)[0]["inicio"]
        return date.fromisoformat(inicio[:10])

    def transcripcion_final(self, clase_id):
        return [(f["inicio_s"], f["texto"]) for f in self._filas(
            "SELECT inicio_s, texto FROM segmentos WHERE clase_id = ? AND pasada = 'final' ORDER BY inicio_s, id",
            clase_id)]

    def estado_resumen(self, clase_id, modo, estado, error=None):
        self._guardar(
            """INSERT INTO resumenes (clase_id, modo, estado, error, actualizado) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT (clase_id) DO UPDATE SET modo = excluded.modo, estado = excluded.estado,
                 error = excluded.error, actualizado = excluded.actualizado""",
            clase_id, modo, estado, error, ahora())

    def resumenes_interrumpidos(self):
        return [(f["clase_id"], f["modo"]) for f in self._filas(
            "SELECT clase_id, modo FROM resumenes WHERE estado = 'procesando'")]

    def temas(self, clase_id):
        return self._filas("SELECT * FROM temas WHERE clase_id = ? ORDER BY inicio_s", clase_id)

    def guardar_temas(self, clase_id, temas, fechas=()):
        """Los temas y las fechas dichas en clase salen del mismo pedido: se guardan juntos."""
        with self._todo_o_nada():
            self.con.execute("DELETE FROM fechas_detectadas WHERE clase_id = ?", (clase_id,))
            self.con.executemany(
                """INSERT INTO fechas_detectadas (clase_id, tipo, titulo, fecha, hora, inicio_s, cita)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [(clase_id, f["tipo"], f["titulo"], f["fecha"], f["hora"], f["inicio_s"], f["cita"]) for f in fechas])
            self.con.executemany(
                "INSERT INTO temas (clase_id, inicio_s, fin_s, titulo, es_contenido) VALUES (?, ?, ?, ?, ?)",
                [(clase_id, t["inicio_s"], t["fin_s"], t["titulo"], t["es_contenido"]) for t in temas])

    def guardar_resumen(self, tema_id, resumen):
        self._guardar("UPDATE temas SET resumen = ?, error = NULL WHERE id = ?",
                      json.dumps(resumen, ensure_ascii=False), tema_id)

    def fallar_tema(self, tema_id, error):
        self._guardar("UPDATE temas SET error = ? WHERE id = ?", error, tema_id)

    # ---------- preguntas (decisión 0008) ----------

    def frases_en_vivo(self, clase_id, desde_s):
        return [(f["inicio_s"], f["texto"]) for f in self._filas(
            "SELECT inicio_s, texto FROM segmentos WHERE clase_id = ? AND pasada = 'vivo' AND inicio_s > ? ORDER BY inicio_s, id",
            clase_id, desde_s)]

    def preguntas(self, clase_id):
        """Todas, también las descartadas: sirven para no volver a preguntar lo mismo."""
        return self._filas("SELECT * FROM preguntas WHERE clase_id = ? ORDER BY inicio_s, id", clase_id)

    _PREGUNTA = """INSERT INTO preguntas (clase_id, tema_id, origen, inicio_s, enunciado, opciones, correcta,
                                         explicacion, estado, creada) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"""

    @staticmethod
    def _datos_pregunta(clase_id, tema_id, origen, estado, p):
        return (clase_id, tema_id, origen, p["inicio_s"], p["enunciado"], json.dumps(p["opciones"], ensure_ascii=False),
                p["correcta"], p["explicacion"], estado, ahora())

    def guardar_preguntas(self, clase_id, tema_id, origen, estado, preguntas):
        with self._todo_o_nada():
            self.con.executemany(self._PREGUNTA, [
                self._datos_pregunta(clase_id, tema_id, origen, estado, p) for p in preguntas])

    def aplicar_revision(self, clase_id, bien, descartadas, corregidas):
        """Una pregunta corregida entra como nueva y la vieja se descarta: lo que se respondió sobre la
        versión equivocada no puede contar para la corregida. corregidas: {id de la vieja: pregunta}"""
        with self._todo_o_nada():
            self.con.executemany("UPDATE preguntas SET estado = 'vigente' WHERE id = ?", [(i,) for i in bien])
            self.con.executemany("UPDATE preguntas SET estado = 'descartada' WHERE id = ?",
                                 [(i,) for i in [*descartadas, *corregidas]])
            self.con.executemany(self._PREGUNTA, [
                self._datos_pregunta(clase_id, None, "vivo", "vigente", p) for p in corregidas.values()])
            self.con.execute(
                """UPDATE preguntas SET tema_id = (
                       SELECT t.id FROM temas t WHERE t.clase_id = preguntas.clase_id AND t.es_contenido
                          AND t.inicio_s <= preguntas.inicio_s AND (t.fin_s IS NULL OR preguntas.inicio_s < t.fin_s))
                    WHERE clase_id = ? AND tema_id IS NULL""", (clase_id,))

    def votadas(self, materia, valor, cuantas=5):
        """Los enunciados que el usuario votó en esa materia, los más nuevos primero."""
        return [f["enunciado"] for f in self._filas(
            """SELECT p.enunciado FROM votos v JOIN preguntas p ON p.id = v.pregunta_id JOIN clases c ON c.id = p.clase_id
                WHERE c.materia = ? AND v.valor = ? ORDER BY v.fecha DESC LIMIT ?""", materia, valor, cuantas)]

    def estado_cuestionario(self, clase_id, estado, error=None):
        self._guardar(
            """INSERT INTO cuestionarios (clase_id, estado, error, actualizado) VALUES (?, ?, ?, ?)
               ON CONFLICT (clase_id) DO UPDATE SET estado = excluded.estado, error = excluded.error,
                 actualizado = excluded.actualizado""", clase_id, estado, error, ahora())

    def cuestionarios_interrumpidos(self):
        return [f["clase_id"] for f in self._filas("SELECT clase_id FROM cuestionarios WHERE estado = 'procesando'")]

    # ---------- chat (decisión 0010) ----------

    def clases_sin_huellas(self, modelo, materia=None):
        """Clases con transcripción final a las que les falta alguna huella de este modelo, la más nueva primero."""
        return [f["id"] for f in self._filas(
            """SELECT c.id FROM clases c
                WHERE (? IS NULL OR c.materia = ?)
                  AND EXISTS (SELECT 1 FROM segmentos s WHERE s.clase_id = c.id AND s.pasada = 'final')
                  AND (NOT EXISTS (SELECT 1 FROM fragmentos f WHERE f.clase_id = c.id)
                       OR EXISTS (SELECT 1 FROM fragmentos f WHERE f.clase_id = c.id AND f.modelo IS NOT ?))
                ORDER BY c.id DESC""", materia, materia, modelo)]

    def fragmentos(self, clase_id):
        return self._filas("SELECT id, texto FROM fragmentos WHERE clase_id = ? ORDER BY inicio_s", clase_id)

    def guardar_fragmentos(self, clase_id, fragmentos):
        """fragmentos: [(inicio_s, fin_s, texto)], todavía sin huella: ya se pueden buscar por palabras."""
        with self._todo_o_nada():
            self.con.execute("DELETE FROM fragmentos WHERE clase_id = ?", (clase_id,))
            self.con.executemany("INSERT INTO fragmentos (clase_id, inicio_s, fin_s, texto) VALUES (?, ?, ?, ?)",
                                 [(clase_id, *f) for f in fragmentos])

    def guardar_huellas(self, modelo, filas):
        """filas: [(id del fragmento, bytes)]"""
        with self._todo_o_nada():
            self.con.executemany("UPDATE fragmentos SET modelo = ?, huella = ? WHERE id = ?",
                                 [(modelo, huella, i) for i, huella in filas])

    def huellas(self, modelo, materia, clase_id=None):
        return self._filas(
            """SELECT f.id, f.huella FROM fragmentos f JOIN clases c ON c.id = f.clase_id
                WHERE f.modelo = ? AND c.materia = ? AND (? IS NULL OR c.id = ?)""", modelo, materia, clase_id, clase_id)

    def fragmentos_con_palabras(self, consulta, materia, clase_id, cuantos):
        """Los ids, el mejor primero: rank es el puntaje BM25, que premia las palabras poco comunes."""
        return [f["id"] for f in self._filas(
            """SELECT f.id FROM fragmentos_palabras p JOIN fragmentos f ON f.id = p.rowid JOIN clases c ON c.id = f.clase_id
                WHERE fragmentos_palabras MATCH ? AND c.materia = ? AND (? IS NULL OR c.id = ?)
                ORDER BY p.rank LIMIT ?""", consulta, materia, clase_id, clase_id, cuantos)]

    def tramos(self, ids):
        """Los fragmentos elegidos, en orden de clase: [(clase_id, inicio_s, fin_s)]"""
        return [tuple(f) for f in self._filas(
            f"""SELECT clase_id, inicio_s, fin_s FROM fragmentos WHERE id IN ({', '.join('?' * len(ids))})
                 ORDER BY clase_id, inicio_s""", *ids)]

    def clases_de(self, materia):
        """Todas las de la materia, en orden: la primera es la Clase 1, igual que en la app."""
        return self._filas("SELECT id, inicio FROM clases WHERE materia = ? ORDER BY id", materia)

    def chat_abierto(self, materia):
        filas = self._filas("SELECT id FROM chats WHERE materia = ? AND abierta ORDER BY id DESC LIMIT 1", materia)
        return filas[0]["id"] if filas else None

    def mensajes(self, chat_id):
        return self._filas("SELECT rol, texto, citas FROM chat_mensajes WHERE chat_id = ? ORDER BY id", chat_id)

    def guardar_intercambio(self, materia, pregunta, respuesta, citas):
        """La pregunta y su respuesta entran juntas: si Claude falla, no queda una pregunta suelta."""
        chat_id = self.chat_abierto(materia)
        with self._todo_o_nada():
            if chat_id is None:
                chat_id = self.con.execute("INSERT INTO chats (materia, actualizado) VALUES (?, ?)", (materia, ahora())).lastrowid
            self.con.execute("UPDATE chats SET actualizado = ? WHERE id = ?", (ahora(), chat_id))
            self.con.executemany(
                "INSERT INTO chat_mensajes (chat_id, rol, texto, citas) VALUES (?, ?, ?, ?)",
                [(chat_id, "user", pregunta, "[]"), (chat_id, "assistant", respuesta, json.dumps(citas))])

    def cerrar_chats(self, materia=None):
        """Sin materia: todos."""
        self._guardar("UPDATE chats SET abierta = 0 WHERE ? IS NULL OR materia = ?", materia, materia)

    def cerrar_chats_quietos(self, desde):
        """Los que no tienen mensajes nuevos desde ese momento (datetime con zona)."""
        for f in self._filas("SELECT id, actualizado FROM chats WHERE abierta"):
            if datetime.fromisoformat(f["actualizado"]) < desde:
                self._guardar("UPDATE chats SET abierta = 0 WHERE id = ?", f["id"])

    def chats_por_resumir(self):
        return self._filas("SELECT id, materia FROM chats WHERE NOT abierta ORDER BY id")

    def guardar_aprendido(self, chat_id, materia, titulo, puntos):
        """Reemplaza la conversación por lo que quedó de ella. Sin puntos, solo la borra."""
        with self._todo_o_nada():
            if puntos:
                self.con.execute("INSERT INTO aprendido (materia, titulo, puntos, fecha) VALUES (?, ?, ?, ?)",
                                 (materia, titulo, json.dumps(puntos, ensure_ascii=False), ahora()))
            self.con.execute("DELETE FROM chats WHERE id = ?", (chat_id,))

    # ---------- glosario y material (decisión 0011) ----------

    def glosario(self, materia):
        """Los términos en uso, en el orden en que se agregaron."""
        return [f["termino"] for f in self._filas(
            "SELECT termino FROM glosario WHERE materia = ? AND en_uso ORDER BY id", materia)]

    def materias(self):
        return [f["nombre"] for f in self._filas("SELECT nombre FROM materias")]

    def crear_material(self, materia, tipo, nombre, formato):
        with self.candado:
            return self.con.execute(
                "INSERT INTO materiales (materia, tipo, nombre, formato, estado, agregado) VALUES (?, ?, ?, ?, 'leyendo', ?)",
                (materia, tipo, nombre, formato, ahora())).lastrowid

    def material(self, material_id):
        filas = self._filas("SELECT * FROM materiales WHERE id = ?", material_id)
        return filas[0] if filas else None

    def materiales_leyendo(self):
        return self._filas("SELECT * FROM materiales WHERE estado = 'leyendo' ORDER BY id")

    def archivo_de_material(self, material_id, archivo):
        self._guardar("UPDATE materiales SET archivo = ? WHERE id = ?", archivo, material_id)

    def estado_material(self, material_id, estado, error=None):
        self._guardar("UPDATE materiales SET estado = ?, error = ? WHERE id = ?", estado, error, material_id)

    _FRAGMENTO = "INSERT INTO material_fragmentos (material_id, pagina, texto) VALUES (?, ?, ?)"

    def guardar_lectura(self, material_id, paginas, faltan, fragmentos):
        """Lo que se leyó del archivo, de una vez. fragmentos: [(página, texto)]"""
        with self._todo_o_nada():
            self.con.execute("DELETE FROM material_fragmentos WHERE material_id = ?", (material_id,))
            self.con.executemany(self._FRAGMENTO, [(material_id, *f) for f in fragmentos])
            self.con.execute("UPDATE materiales SET estado = 'listo', error = NULL, paginas = ?, faltan = ? WHERE id = ?",
                             (paginas, json.dumps(faltan), material_id))

    def guardar_leidas(self, material_id, leidas, faltan, fragmentos):
        """Las páginas que leyó Claude reemplazan lo poco que se había podido leer de ellas."""
        with self._todo_o_nada():
            self.con.executemany("DELETE FROM material_fragmentos WHERE material_id = ? AND pagina = ?",
                                 [(material_id, n) for n in leidas])
            self.con.executemany(self._FRAGMENTO, [(material_id, *f) for f in fragmentos])
            # con texto nuevo puede haber términos nuevos
            self.con.execute("UPDATE materiales SET faltan = ?, sugerido = 0 WHERE id = ?", (json.dumps(faltan), material_id))

    def borrar_material(self, material_id):
        self._guardar("DELETE FROM materiales WHERE id = ?", material_id)

    def materiales_sin_sugerir(self):
        """Material académico ya leído, con texto, donde todavía no se buscaron términos."""
        return self._filas(
            """SELECT * FROM materiales m WHERE tipo = 'academico' AND estado = 'listo' AND NOT sugerido
                  AND EXISTS (SELECT 1 FROM material_fragmentos f WHERE f.material_id = m.id) ORDER BY id""")

    def textos_de_material(self, material_id):
        return [f["texto"] for f in self._filas(
            "SELECT texto FROM material_fragmentos WHERE material_id = ? ORDER BY pagina, id", material_id)]

    def terminos_vistos(self, materia):
        """En uso, descartados o todavía sugeridos: no hace falta volver a proponerlos."""
        return [f["termino"] for f in self._filas(
            """SELECT termino FROM glosario WHERE materia = ?
                UNION SELECT s.termino FROM terminos_sugeridos s JOIN materiales m ON m.id = s.material_id WHERE m.materia = ?""",
            materia, materia)]

    def guardar_sugeridos(self, material_id, terminos):
        with self._todo_o_nada():
            self.con.executemany("INSERT OR IGNORE INTO terminos_sugeridos (material_id, termino) VALUES (?, ?)",
                                 [(material_id, t) for t in terminos])
            self.con.execute("UPDATE materiales SET sugerido = 1 WHERE id = ?", (material_id,))

    def material_sin_huellas(self, modelo, cuantos):
        return self._filas("SELECT id, texto FROM material_fragmentos WHERE modelo IS NOT ? ORDER BY id LIMIT ?", modelo, cuantos)

    def guardar_huellas_material(self, modelo, filas):
        with self._todo_o_nada():
            self.con.executemany("UPDATE material_fragmentos SET modelo = ?, huella = ? WHERE id = ?",
                                 [(modelo, huella, i) for i, huella in filas])

    def huellas_material(self, modelo, materia, tipo):
        return self._filas(
            """SELECT f.id, f.huella FROM material_fragmentos f JOIN materiales m ON m.id = f.material_id
                WHERE f.modelo = ? AND m.materia = ? AND m.tipo = ?""", modelo, materia, tipo)

    def material_con_palabras(self, consulta, materia, tipo, cuantos):
        return [f["id"] for f in self._filas(
            """SELECT f.id FROM material_palabras p JOIN material_fragmentos f ON f.id = p.rowid
                 JOIN materiales m ON m.id = f.material_id
                WHERE material_palabras MATCH ? AND m.materia = ? AND m.tipo = ? ORDER BY p.rank LIMIT ?""",
            consulta, materia, tipo, cuantos)]

    def fragmentos_de_material(self, ids):
        """Los elegidos, en el orden del archivo."""
        return self._filas(
            f"""SELECT f.material_id, f.pagina, f.texto, m.nombre, m.tipo, m.formato
                  FROM material_fragmentos f JOIN materiales m ON m.id = f.material_id
                 WHERE f.id IN ({', '.join('?' * len(ids))}) ORDER BY m.tipo, m.id, f.pagina, f.id""", *ids)

    def primeros_de_evaluaciones(self, materia, cuantos):
        """El principio de cada evaluación, la última que se agregó primero."""
        return [f["id"] for f in self._filas(
            """SELECT min(f.id) AS id FROM material_fragmentos f JOIN materiales m ON m.id = f.material_id
                WHERE m.materia = ? AND m.tipo = 'evaluacion' GROUP BY m.id ORDER BY m.id DESC LIMIT ?""", materia, cuantos)]

    # ---------- Telegram (decisión 0009) ----------

    def ajustes(self):
        return {f["clave"]: f["valor"] for f in self._filas("SELECT clave, valor FROM ajustes")}

    def eventos_desde(self, dia):
        return self._filas(
            """SELECT e.id, e.creado, e.titulo, e.fecha, e.hora, m.nombre AS materia
                 FROM eventos e LEFT JOIN materias m ON m.id = e.materia_id
                WHERE e.fecha >= ? ORDER BY e.fecha LIMIT 300""", dia)

    def candidatas_telegram(self, desde):
        """Preguntas de las clases dadas desde ese día, la mejor primero: las de un momento marcado para repasar
        (a menos de 2 minutos; si no, en el mismo tema), después las falladas y al final las que nunca salieron.
        Si de esa materia ya se respondió en Telegram una de ese día, no hay candidatas."""
        return self._filas(
            """SELECT p.*, c.materia, substr(c.inicio, 1, 10) AS dia,
                      EXISTS (SELECT 1 FROM marcas m WHERE m.clase_id = p.clase_id AND m.tipo = 'repasar'
                                 AND abs(m.segundo - p.inicio_s) <= 120) AS marcada,
                      EXISTS (SELECT 1 FROM marcas m JOIN temas t ON t.id = p.tema_id
                               WHERE m.clase_id = p.clase_id AND m.tipo = 'repasar'
                                 AND m.segundo >= t.inicio_s AND (t.fin_s IS NULL OR m.segundo < t.fin_s)) AS en_tema_marcado
                 FROM preguntas p JOIN clases c ON c.id = p.clase_id
                 LEFT JOIN votos v ON v.pregunta_id = p.id
                WHERE substr(c.inicio, 1, 10) >= ? AND p.estado = 'vigente' AND coalesce(v.valor, 0) != -1
                  AND NOT EXISTS (SELECT 1 FROM respuestas r JOIN preguntas p2 ON p2.id = r.pregunta_id
                                    JOIN clases c2 ON c2.id = p2.clase_id
                                   WHERE r.origen = 'telegram' AND c2.materia = c.materia
                                     AND substr(c2.inicio, 1, 10) = substr(c.inicio, 1, 10))
                ORDER BY marcada DESC, en_tema_marcado DESC, p.id IN (SELECT pregunta_id FROM para_repasar) DESC,
                         EXISTS (SELECT 1 FROM respuestas r WHERE r.pregunta_id = p.id), p.id""", desde)

    def pregunta(self, pregunta_id):
        filas = self._filas("SELECT * FROM preguntas WHERE id = ?", pregunta_id)
        return filas[0] if filas else None

    def respondidas_en_telegram(self):
        """Las últimas 200, para confirmarle a la nube que ya están guardadas (ella borra todo a los 30 días)."""
        return self._filas(
            """SELECT DISTINCT p.id, p.creada FROM respuestas r JOIN preguntas p ON p.id = r.pregunta_id
                WHERE r.origen = 'telegram' ORDER BY r.fecha DESC LIMIT 200""")

    # ---------- lotes y gasto ----------

    _GASTO = """INSERT INTO gastos (fecha, clase_id, uso, modelo, tokens_entrada, tokens_salida, usd)
                VALUES (?, ?, ?, ?, ?, ?, ?)"""

    def anotar_gasto(self, clase_id, uso, modelo, entrada, salida, usd):
        self._guardar(self._GASTO, ahora(), clase_id, uso, modelo, entrada, salida, usd)

    def abrir_lote(self, lote_id, clase_id, estimado_usd):
        self._guardar("INSERT INTO lotes (id, clase_id, estado, estimado_usd, creado) VALUES (?, ?, 'abierto', ?, ?)",
                      lote_id, clase_id, estimado_usd, ahora())

    def lotes_abiertos(self, clase_id=None):
        """Sin clase: todos los que falta ir a buscar (también los cancelados, por su costo)."""
        if clase_id is None:
            return self._filas("SELECT * FROM lotes WHERE estado != 'cerrado'")
        return self._filas("SELECT * FROM lotes WHERE estado = 'abierto' AND clase_id = ?", clase_id)

    def marcar_lote(self, lote_id, estado):
        self._guardar("UPDATE lotes SET estado = ? WHERE id = ?", estado, lote_id)

    def cerrar_lote(self, lote_id, clase_id, cobros):
        """Cierra el lote y anota su costo a la vez, para no contarlo dos veces ni perderlo."""
        with self._todo_o_nada():
            self.con.execute("UPDATE lotes SET estado = 'cerrado' WHERE id = ?", (lote_id,))
            self.con.executemany(self._GASTO, [(ahora(), clase_id, "resumen", *c) for c in cobros])

    def tope_usd(self):
        filas = self._filas("SELECT valor FROM ajustes WHERE clave = 'tope_usd'")
        if not filas:
            return TOPE_USD
        return math.inf if filas[0]["valor"] == SIN_TOPE else float(filas[0]["valor"])

    def gasto_de_clase(self, clase_id):
        return self._filas("SELECT coalesce(sum(usd), 0) AS total FROM gastos WHERE clase_id = ?", clase_id)[0]["total"]

    def gasto_del_mes(self):
        """Lo gastado este mes más lo reservado por lotes que todavía no contestaron."""
        return self._filas(
            """SELECT (SELECT coalesce(sum(usd), 0) FROM gastos WHERE substr(fecha, 1, 7) = ?)
                    + (SELECT coalesce(sum(estimado_usd), 0) FROM lotes WHERE estado != 'cerrado') AS total""",
            ahora()[:7])[0]["total"]

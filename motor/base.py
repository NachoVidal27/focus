"""Acceso del motor a la base SQLite (decisión 0003).

El motor solo ESCRIBE sus tablas: transcripciones y segmentos. La tabla clases la escribe la app.
La estructura (db/migraciones) la aplica la app al arrancar; el motor solo se conecta.
"""
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

MIGRACIONES = Path(__file__).parent.parent / "db" / "migraciones"
TABLAS = {"clases", "transcripciones", "segmentos"}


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
        # isolation_level=None: cada orden se guarda al instante, salvo dentro de "with self._tx()"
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

    def reemplazar_final(self, clase_id, filas):
        """Guarda la transcripción final de una vez: o queda toda, o no queda nada."""
        with self.candado:
            self.con.execute("BEGIN")
            try:
                self.con.execute("DELETE FROM segmentos WHERE clase_id = ? AND pasada = 'final'", (clase_id,))
                self.con.executemany(
                    "INSERT INTO segmentos (clase_id, pasada, inicio_s, texto) VALUES (?, 'final', ?, ?)",
                    [(clase_id, s, t) for s, t in filas])
                self.con.execute("COMMIT")
            except Exception:
                self.con.execute("ROLLBACK")
                raise

    def pendientes(self):
        """Clases sin transcripción final que todavía tienen el audio: la app se cerró grabando o
        procesando, o falló algo (si era un error del código y ya se corrigió, se vuelve a intentar)."""
        with self.candado:
            filas = self.con.execute(
                "SELECT clase_id, audio FROM transcripciones WHERE estado IN ('grabando', 'procesando', 'error')"
            ).fetchall()
        return [(f["clase_id"], Path(f["audio"])) for f in filas if f["audio"] and Path(f["audio"]).exists()]

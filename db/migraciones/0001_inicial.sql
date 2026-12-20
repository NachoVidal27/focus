-- Estructura inicial de la base de Focus (decisión 0003).
--
-- La app la aplica al arrancar; Python solo se conecta. Cada tabla tiene UN solo programa que escribe:
--   clases           -> la app   (lo que carga el usuario al iniciar y terminar una clase)
--   transcripciones  -> Python   (en qué estado está el procesamiento de cada clase)
--   segmentos        -> Python   (el texto, con el segundo de la clase en que se dijo)
-- Los dos leen todo. Si una tabla nueva no sabe a quién pertenece, todavía no está lista para crearse.
-- Las fechas se guardan como texto ISO 8601 con zona horaria (por ejemplo 2026-12-20T19:30:00-03:00).

CREATE TABLE IF NOT EXISTS clases (
    id      INTEGER PRIMARY KEY,
    materia TEXT NOT NULL DEFAULT '',
    titulo  TEXT NOT NULL DEFAULT '',
    app     TEXT NOT NULL,            -- programa capturado: Zoom.exe, chrome.exe...
    inicio  TEXT NOT NULL,
    fin     TEXT
);

CREATE TABLE IF NOT EXISTS transcripciones (
    clase_id    INTEGER PRIMARY KEY REFERENCES clases(id) ON DELETE CASCADE,
    estado      TEXT NOT NULL CHECK (estado IN ('grabando', 'procesando', 'lista', 'error')),
    audio       TEXT,                 -- ruta del WAV; se borra a las 24 horas
    duracion_s  REAL,
    error       TEXT,
    actualizado TEXT NOT NULL
);

-- pasada 'vivo': modelo chico durante la clase. 'final': modelo grande al terminar (la que se usa para resúmenes).
CREATE TABLE IF NOT EXISTS segmentos (
    id       INTEGER PRIMARY KEY,
    clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    pasada   TEXT NOT NULL CHECK (pasada IN ('vivo', 'final')),
    inicio_s REAL NOT NULL,
    texto    TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS segmentos_por_clase ON segmentos (clase_id, pasada, inicio_s);

-- Resúmenes con Claude y control de gasto (decisión 0004).
--
-- Quién escribe cada tabla (regla de la decisión 0003):
--   ajustes    -> la app    (lo que el usuario elige en Configuración; la clave de Claude NO va acá)
--   resumenes  -> Python    (en qué estado está el resumen de cada clase)
--   temas      -> Python    (los temas de la clase y el resumen de cada uno)
--   lotes      -> Python    (pedidos enviados por Batch que todavía hay que ir a buscar)
--   gastos     -> Python    (cuánto costó cada llamada a Claude)

CREATE TABLE IF NOT EXISTS ajustes (
    clave TEXT PRIMARY KEY,           -- por ahora solo 'tope_usd'
    valor TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS resumenes (
    clase_id    INTEGER PRIMARY KEY REFERENCES clases(id) ON DELETE CASCADE,
    modo        TEXT NOT NULL CHECK (modo IN ('lote', 'express')),
    -- en_lote: enviado por Batch, esperando respuesta. frenado: no se envió porque se pasaba del tope.
    estado      TEXT NOT NULL CHECK (estado IN ('procesando', 'en_lote', 'listo', 'frenado', 'error')),
    error       TEXT,
    actualizado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS temas (
    id           INTEGER PRIMARY KEY,
    clase_id     INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    inicio_s     REAL NOT NULL,
    fin_s        REAL,                -- NULL en el último tema: llega hasta el final de la clase
    titulo       TEXT NOT NULL,
    es_contenido INTEGER NOT NULL,    -- 0: charla, recreo, avisos (no se resume)
    resumen      TEXT,                -- JSON: {"idea_central", "puntos": [{"texto", "ejemplo", "inicio_s"}]}
    error        TEXT
);

CREATE INDEX IF NOT EXISTS temas_por_clase ON temas (clase_id, inicio_s);

CREATE TABLE IF NOT EXISTS lotes (
    id           TEXT PRIMARY KEY,    -- el identificador que devuelve Claude
    clase_id     INTEGER REFERENCES clases(id) ON DELETE SET NULL,
    -- cancelado: el usuario pidió el express; igual se consulta, para anotar lo que se haya cobrado
    estado       TEXT NOT NULL CHECK (estado IN ('abierto', 'cancelado', 'cerrado')),
    estimado_usd REAL NOT NULL,       -- se reserva del tope hasta saber el costo real
    creado       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gastos (
    id             INTEGER PRIMARY KEY,
    fecha          TEXT NOT NULL,
    clase_id       INTEGER REFERENCES clases(id) ON DELETE SET NULL,
    uso            TEXT NOT NULL,     -- 'temas' o 'resumen'
    modelo         TEXT NOT NULL,
    tokens_entrada INTEGER NOT NULL,
    tokens_salida  INTEGER NOT NULL,
    usd            REAL NOT NULL
);

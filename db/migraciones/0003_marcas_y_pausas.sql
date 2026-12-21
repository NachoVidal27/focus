-- Botonera flotante: marcas del usuario y tramos fuera de registro (decisión 0005).
--
-- Quién escribe cada tabla (regla de la decisión 0003):
--   marcas  -> la app    (lo que el usuario aprieta en la botonera)
--   pausas  -> Python    (es quien corta la captura, así que sabe el momento exacto)

CREATE TABLE IF NOT EXISTS marcas (
    id       INTEGER PRIMARY KEY,
    clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    tipo     TEXT NOT NULL CHECK (tipo IN ('importante', 'repasar')),
    segundo  REAL NOT NULL            -- cuándo se apretó el botón; la app le suma los 15 s previos al mostrarla
);

CREATE INDEX IF NOT EXISTS marcas_por_clase ON marcas (clase_id, segundo);

CREATE TABLE IF NOT EXISTS pausas (
    id       INTEGER PRIMARY KEY,
    clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    inicio_s REAL NOT NULL,
    fin_s    REAL                     -- NULL: sigue en pausa, o la app se cerró en pausa
);

CREATE INDEX IF NOT EXISTS pausas_por_clase ON pausas (clase_id, inicio_s);

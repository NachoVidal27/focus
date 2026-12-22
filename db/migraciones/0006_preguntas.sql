-- Preguntas en vivo y cuestionario (decisión 0008).
--
-- Quién escribe cada tabla (regla de la decisión 0003):
--   preguntas      -> Python    (las escribe Claude: durante la clase o al terminarla)
--   cuestionarios  -> Python    (en qué estado está la creación de las preguntas de cada clase)
--   respuestas     -> la app    (cada vez que el usuario responde, con fecha y dónde)
--   votos          -> la app    (👍 y 👎)

CREATE TABLE IF NOT EXISTS preguntas (
    id          INTEGER PRIMARY KEY,
    clase_id    INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    tema_id     INTEGER REFERENCES temas(id) ON DELETE SET NULL,  -- NULL en las de vivo, hasta que hay temas
    origen      TEXT NOT NULL CHECK (origen IN ('vivo', 'clase')),
    inicio_s    REAL NOT NULL,        -- en qué momento de la clase se explicó
    enunciado   TEXT NOT NULL,
    opciones    TEXT NOT NULL,        -- JSON: ["...", "...", "...", "..."], ya mezcladas
    correcta    INTEGER NOT NULL,     -- posición en opciones, desde 0
    explicacion TEXT NOT NULL,
    -- sin_revisar: salió de la transcripción en vivo y falta compararla con la final.
    -- descartada: no se muestra más. No se borra, para conservar sus respuestas.
    estado      TEXT NOT NULL CHECK (estado IN ('sin_revisar', 'vigente', 'descartada')),
    creada      TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS preguntas_por_clase ON preguntas (clase_id, estado);

CREATE TABLE IF NOT EXISTS cuestionarios (
    clase_id    INTEGER PRIMARY KEY REFERENCES clases(id) ON DELETE CASCADE,
    estado      TEXT NOT NULL CHECK (estado IN ('procesando', 'listo', 'frenado', 'error')),
    error       TEXT,
    actualizado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS respuestas (
    id          INTEGER PRIMARY KEY,
    pregunta_id INTEGER NOT NULL REFERENCES preguntas(id) ON DELETE CASCADE,
    elegida     INTEGER,              -- posición en opciones; NULL: quedó sin responder en un simulacro
    acierto     INTEGER NOT NULL,
    origen      TEXT NOT NULL CHECK (origen IN ('vivo', 'estudio', 'simulacro', 'telegram')),
    fecha       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS respuestas_por_pregunta ON respuestas (pregunta_id, fecha);

CREATE TABLE IF NOT EXISTS votos (
    pregunta_id INTEGER PRIMARY KEY REFERENCES preguntas(id) ON DELETE CASCADE,
    valor       INTEGER NOT NULL CHECK (valor IN (-1, 1)),
    fecha       TEXT NOT NULL
);

-- Falladas que siguen "para repasar": hay un error y ningún acierto en un día posterior.
CREATE VIEW IF NOT EXISTS para_repasar AS
SELECT f.pregunta_id
  FROM (SELECT pregunta_id, max(fecha) AS fecha FROM respuestas WHERE NOT acierto GROUP BY pregunta_id) f
 WHERE NOT EXISTS (SELECT 1 FROM respuestas r WHERE r.pregunta_id = f.pregunta_id AND r.acierto
                      AND substr(r.fecha, 1, 10) > substr(f.fecha, 1, 10));

-- Panel de inicio y calendario (decisión 0006).
--
-- Quién escribe cada tabla (regla de la decisión 0003):
--   materias           -> la app    (nombre y color; antes salían de las clases grabadas)
--   horarios           -> la app    (cuándo se cursa cada materia en el semestre)
--   eventos            -> la app    (entregas, parciales y otros, cargados a mano o aceptados de una clase)
--   fechas_detectadas  -> Python    (fechas que se dijeron en clase; las encuentra Haiku junto con los temas)
--   fechas_descartadas -> la app    (las que el usuario descartó, para no volver a sugerirlas)
--   avisos             -> la app    (recordatorios ya mostrados, para no repetirlos)
-- Fechas del calendario: 'AAAA-MM-DD'. Horas: 'HH:MM' en hora local.

CREATE TABLE IF NOT EXISTS materias (
    id     INTEGER PRIMARY KEY,
    nombre TEXT NOT NULL UNIQUE,      -- clases.materia guarda este mismo nombre
    color  TEXT NOT NULL
);

-- las materias que ya existían, en el orden en que aparecieron: así conservan el color que tenían
INSERT OR IGNORE INTO materias (nombre, color)
SELECT materia,
       CASE (ROW_NUMBER() OVER (ORDER BY min(id)) - 1) % 3
            WHEN 0 THEN '#3DD9C5' WHEN 1 THEN '#FFA24C' ELSE '#F57FBF' END
  FROM clases WHERE materia != '' GROUP BY materia ORDER BY min(id);

CREATE TABLE IF NOT EXISTS horarios (
    id         INTEGER PRIMARY KEY,
    materia_id INTEGER NOT NULL REFERENCES materias(id) ON DELETE CASCADE,
    dia        INTEGER NOT NULL CHECK (dia BETWEEN 1 AND 7),   -- 1 lunes ... 7 domingo
    inicio     TEXT NOT NULL,
    fin        TEXT NOT NULL,
    desde      TEXT NOT NULL,         -- primer y último día del semestre
    hasta      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS fechas_detectadas (
    id       INTEGER PRIMARY KEY,
    clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    tipo     TEXT NOT NULL CHECK (tipo IN ('clase', 'entrega', 'parcial', 'otro')),
    titulo   TEXT NOT NULL,
    fecha    TEXT NOT NULL,
    hora     TEXT,
    inicio_s REAL NOT NULL,           -- en qué momento de la clase se dijo
    cita     TEXT NOT NULL            -- la frase, para que el usuario reconozca de dónde salió
);

CREATE TABLE IF NOT EXISTS eventos (
    id           INTEGER PRIMARY KEY,
    materia_id   INTEGER REFERENCES materias(id) ON DELETE SET NULL,
    tipo         TEXT NOT NULL CHECK (tipo IN ('clase', 'entrega', 'parcial', 'otro')),
    titulo       TEXT NOT NULL,
    fecha        TEXT NOT NULL,
    hora         TEXT,                -- NULL: todo el día
    detectada_id INTEGER REFERENCES fechas_detectadas(id) ON DELETE SET NULL,
    creado       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS eventos_por_fecha ON eventos (fecha);

CREATE TABLE IF NOT EXISTS fechas_descartadas (
    detectada_id INTEGER PRIMARY KEY REFERENCES fechas_detectadas(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS avisos (
    clave   TEXT PRIMARY KEY,         -- 'evento:12:3' (3 días antes) o 'clase:4:2026-12-22'
    enviado TEXT NOT NULL
);

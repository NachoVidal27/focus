-- Glosario y material por materia (decisión 0011).
--
-- Quién escribe cada tabla (regla de la decisión 0003):
--   materiales           -> Python    (copia el archivo, lo lee y anota en qué estado está)
--   material_fragmentos  -> Python    (el texto de cada página, con su huella para el chat)
--   terminos_sugeridos   -> Python    (los propone Haiku leyendo el material académico)
--   glosario             -> la app    (los que el usuario usa, y los que sacó, para no volver a sugerirlos)

CREATE TABLE IF NOT EXISTS materiales (
    id       INTEGER PRIMARY KEY,
    materia  TEXT NOT NULL,           -- el nombre, como en clases.materia
    tipo     TEXT NOT NULL CHECK (tipo IN ('evaluacion', 'academico')),
    nombre   TEXT NOT NULL,           -- el del archivo original, sin la extensión
    formato  TEXT NOT NULL CHECK (formato IN ('pdf', 'pptx', 'docx')),
    archivo  TEXT,                    -- la copia, en la carpeta "material" junto a la base
    estado   TEXT NOT NULL CHECK (estado IN ('leyendo', 'listo', 'error')),
    paginas  INTEGER,                 -- NULL: no se sabe (un Word puede no traerlas) o todavía no se leyó
    faltan   TEXT NOT NULL DEFAULT '[]', -- JSON: las páginas que son una imagen y no se pudieron leer
    error    TEXT,
    sugerido INTEGER NOT NULL DEFAULT 0, -- 1: ya se buscaron términos para el glosario
    agregado TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS materiales_por_materia ON materiales (materia, tipo, id);

CREATE TABLE IF NOT EXISTS material_fragmentos (
    id          INTEGER PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES materiales(id) ON DELETE CASCADE,
    pagina      INTEGER,              -- desde 1; NULL si el archivo no dice dónde termina cada una
    texto       TEXT NOT NULL,
    modelo      TEXT,                 -- igual que en fragmentos: NULL, todavía sin huella
    huella      BLOB
);

CREATE INDEX IF NOT EXISTS material_fragmentos_por_material ON material_fragmentos (material_id, pagina, id);

CREATE VIRTUAL TABLE IF NOT EXISTS material_palabras USING fts5(
    texto, content='material_fragmentos', content_rowid='id', tokenize='unicode61 remove_diacritics 2');

CREATE TRIGGER IF NOT EXISTS material_fragmento_nuevo AFTER INSERT ON material_fragmentos BEGIN
    INSERT INTO material_palabras (rowid, texto) VALUES (new.id, new.texto);
END;

CREATE TRIGGER IF NOT EXISTS material_fragmento_borrado AFTER DELETE ON material_fragmentos BEGIN
    INSERT INTO material_palabras (material_palabras, rowid, texto) VALUES ('delete', old.id, old.texto);
END;

CREATE TABLE IF NOT EXISTS terminos_sugeridos (
    id          INTEGER PRIMARY KEY,
    material_id INTEGER NOT NULL REFERENCES materiales(id) ON DELETE CASCADE,
    termino     TEXT NOT NULL COLLATE NOCASE,
    UNIQUE (material_id, termino)
);

CREATE TABLE IF NOT EXISTS glosario (
    id      INTEGER PRIMARY KEY,
    materia TEXT NOT NULL,
    termino TEXT NOT NULL COLLATE NOCASE,
    en_uso  INTEGER NOT NULL,         -- 0: lo descartó o lo sacó
    UNIQUE (materia, termino)
);

-- Si se cambia el nombre de una materia, su material y su glosario la siguen.
CREATE TRIGGER IF NOT EXISTS materia_renombrada_material AFTER UPDATE OF nombre ON materias WHEN old.nombre != new.nombre BEGIN
    UPDATE materiales SET materia = new.nombre WHERE materia = old.nombre;
    UPDATE OR IGNORE glosario SET materia = new.nombre WHERE materia = old.nombre;
END;

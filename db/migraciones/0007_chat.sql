-- Chat de la biblioteca (decisión 0010).
--
-- Quién escribe cada tabla (regla de la decisión 0003): todas, Python.
--   fragmentos     -> la transcripción final cortada en tramos de alrededor de un minuto, con su huella
--   chats          -> las conversaciones abiertas, o cerradas que todavía falta resumir
--   chat_mensajes  -> lo que se dijo en ellas. Se borra al resumirlas: no queda la conversación completa
--   aprendido      -> lo que quedó de cada conversación

CREATE TABLE IF NOT EXISTS fragmentos (
    id       INTEGER PRIMARY KEY,
    clase_id INTEGER NOT NULL REFERENCES clases(id) ON DELETE CASCADE,
    inicio_s REAL NOT NULL,
    fin_s    REAL NOT NULL,           -- hasta dónde llega, sin incluirlo: donde empieza el siguiente
    texto    TEXT NOT NULL,
    modelo   TEXT,                    -- con qué modelo se calculó la huella; NULL: todavía no tiene
    huella   BLOB                     -- embedding: números float32, uno detrás de otro
);

CREATE INDEX IF NOT EXISTS fragmentos_por_clase ON fragmentos (clase_id, inicio_s);

-- Índice de palabras (FTS5, viene con SQLite). No distingue tildes ni mayúsculas. No guarda otra copia
-- del texto: lo lee de fragmentos, y los disparadores lo mantienen al día.
CREATE VIRTUAL TABLE IF NOT EXISTS fragmentos_palabras USING fts5(
    texto, content='fragmentos', content_rowid='id', tokenize='unicode61 remove_diacritics 2');

CREATE TRIGGER IF NOT EXISTS fragmento_nuevo AFTER INSERT ON fragmentos BEGIN
    INSERT INTO fragmentos_palabras (rowid, texto) VALUES (new.id, new.texto);
END;

CREATE TRIGGER IF NOT EXISTS fragmento_borrado AFTER DELETE ON fragmentos BEGIN
    INSERT INTO fragmentos_palabras (fragmentos_palabras, rowid, texto) VALUES ('delete', old.id, old.texto);
END;

CREATE TABLE IF NOT EXISTS chats (
    id          INTEGER PRIMARY KEY,
    materia     TEXT NOT NULL,        -- el nombre, como en clases.materia
    abierta     INTEGER NOT NULL DEFAULT 1,
    actualizado TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_mensajes (
    id      INTEGER PRIMARY KEY,
    chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    rol     TEXT NOT NULL CHECK (rol IN ('user', 'assistant')),
    texto   TEXT NOT NULL,
    citas   TEXT NOT NULL DEFAULT '[]' -- JSON: [{"clase_id", "inicio_s"}]; inicio_s null: la clase entera
);

CREATE INDEX IF NOT EXISTS chat_mensajes_por_chat ON chat_mensajes (chat_id, id);

CREATE TABLE IF NOT EXISTS aprendido (
    id      INTEGER PRIMARY KEY,
    materia TEXT NOT NULL,
    titulo  TEXT NOT NULL,
    puntos  TEXT NOT NULL,            -- JSON: [{"texto", "cita": {"clase_id", "inicio_s"} o null}]
    fecha   TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS aprendido_por_materia ON aprendido (materia, id);

-- Si se cambia el nombre de una materia, sus conversaciones y lo aprendido la siguen.
CREATE TRIGGER IF NOT EXISTS materia_renombrada AFTER UPDATE OF nombre ON materias WHEN old.nombre != new.nombre BEGIN
    UPDATE chats SET materia = new.nombre WHERE materia = old.nombre;
    UPDATE aprendido SET materia = new.nombre WHERE materia = old.nombre;
END;

-- Lo mínimo para mandar por Telegram con la PC apagada (decisión 0009).
-- Acá solo hay cosas pendientes: lo que ya se mandó y Focus ya bajó, se borra.
-- Las horas se guardan en segundos desde 1970; los días, como 'AAAA-MM-DD' en la hora local del usuario.

CREATE TABLE usuarios (
    id           INTEGER PRIMARY KEY,
    clave_hash   TEXT NOT NULL UNIQUE,   -- huella de la clave que Focus guarda en Windows; la clave no se guarda acá
    codigo       TEXT UNIQUE,            -- el que viaja en el enlace de Telegram para conectar, por 15 minutos
    codigo_vence INTEGER NOT NULL,
    chat_id      INTEGER UNIQUE,         -- NULL: todavía no abrió el enlace
    hora         TEXT NOT NULL DEFAULT '09:00',
    desfase_min  INTEGER NOT NULL DEFAULT 0  -- minutos entre su hora local y la de Greenwich; Uruguay es -180
);

-- Una sola por materia y por día de clase: la clave primaria lo asegura.
CREATE TABLE preguntas (
    usuario_id  INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    dia         TEXT NOT NULL,           -- el día de la clase: la pregunta sale al día siguiente
    materia     TEXT NOT NULL,
    clave       TEXT NOT NULL,           -- con esto Focus reconoce de qué pregunta es la respuesta
    enunciado   TEXT NOT NULL,
    opciones    TEXT NOT NULL,           -- JSON: ["...", "...", "...", "..."]
    correcta    INTEGER NOT NULL,
    explicacion TEXT NOT NULL,
    enviada     INTEGER,
    encuesta    TEXT UNIQUE,             -- el identificador que le da Telegram al quiz
    elegida     INTEGER,
    respondida  INTEGER,
    PRIMARY KEY (usuario_id, dia, materia)
);

CREATE TABLE eventos (
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id) ON DELETE CASCADE,
    clave      TEXT NOT NULL,
    titulo     TEXT NOT NULL,
    materia    TEXT NOT NULL,
    fecha      TEXT NOT NULL,
    hora       TEXT,
    dias       TEXT NOT NULL,            -- JSON: cuántos días antes avisar, por ejemplo [3, 1]
    avisado    TEXT,                     -- 'fecha:días' del último recordatorio, para no repetirlo
    PRIMARY KEY (usuario_id, clave)
);

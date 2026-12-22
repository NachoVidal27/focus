-- Idioma de cada clase, para que Whisper no tenga que adivinarlo (decisión 0007).
--
-- Quién escribe (regla de la decisión 0003): las dos columnas, la app.
--   materias.idioma -> el de siempre de esa materia; lo elige el usuario en Ajustes
--   clases.idioma   -> el que se usó en esa clase; se copia de la materia al iniciarla
-- Códigos de Whisper: 'es' español, 'en' inglés.

ALTER TABLE materias ADD COLUMN idioma TEXT NOT NULL DEFAULT 'es' CHECK (idioma IN ('es', 'en'));
ALTER TABLE clases ADD COLUMN idioma TEXT NOT NULL DEFAULT 'es' CHECK (idioma IN ('es', 'en'));

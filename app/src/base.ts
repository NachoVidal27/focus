// Lectura de la base SQLite desde la ventana (decisión 0003).
// La app solo ESCRIBE clases, marcas, ajustes, materias, horarios, eventos, fechas_descartadas, avisos, respuestas, votos y glosario;
// todas las demás las escribe el motor.
import Database from "@tauri-apps/plugin-sql";
import type { Cita, CitaClase, RespuestaTelegram } from "./motor";

let conexion: Promise<Database> | null = null;
const base = () => (conexion ??= Database.load("sqlite:focus.db"));

export type Clase = {
  id: number;
  materia: string;
  app: string;
  inicio: string;
  fin: string | null;
  estado: "grabando" | "procesando" | "lista" | "error" | null;
  duracion_s: number | null;
};

export type Segmento = { pasada: "vivo" | "final"; inicio_s: number; texto: string };

/** Fecha y hora local con zona horaria, por ejemplo 2026-12-20T19:30:00-03:00 */
function ahora() {
  const d = new Date();
  const dos = (n: number) => String(Math.abs(n)).padStart(2, "0");
  const zona = -d.getTimezoneOffset();
  return (
    `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())}T` +
    `${dos(d.getHours())}:${dos(d.getMinutes())}:${dos(d.getSeconds())}` +
    `${zona >= 0 ? "+" : "-"}${dos(Math.trunc(zona / 60))}:${dos(zona % 60)}`
  );
}

/** idioma: el que va a usar Whisper en las dos pasadas (decisión 0007). */
export async function crearClase(materia: string, app: string, idioma: Idioma): Promise<number> {
  await crearMateria(materia, idioma); // una materia nueva escrita al iniciar queda en la lista, si hay lugar
  const r = await (await base()).execute("INSERT INTO clases (materia, app, inicio, idioma) VALUES ($1, $2, $3, $4)", [
    materia,
    app,
    ahora(),
    idioma,
  ]);
  return r.lastInsertId as number;
}

export async function terminarClase(id: number) {
  await (await base()).execute("UPDATE clases SET fin = $1 WHERE id = $2", [ahora(), id]);
}

/** Si el motor no pudo arrancar la clase (por ejemplo, Zoom no estaba abierto), no queda registro.
 *  Si ya había empezado a grabar NO se borra: se perdería la transcripción por un error posterior. */
export async function borrarClase(id: number) {
  await (await base()).execute(
    `DELETE FROM clases WHERE id = $1
        AND NOT EXISTS (SELECT 1 FROM transcripciones WHERE clase_id = $1 AND audio IS NOT NULL)`,
    [id],
  );
}

export async function listarClases(): Promise<Clase[]> {
  return (await base()).select<Clase[]>(
    `SELECT c.id, c.materia, c.app, c.inicio, c.fin, t.estado, t.duracion_s
       FROM clases c LEFT JOIN transcripciones t ON t.clase_id = c.id
      ORDER BY c.id DESC`,
  );
}

/** La transcripción final (modelo grande) si ya está; si no, la de la clase en vivo. */
export async function segmentos(claseId: number): Promise<Segmento[]> {
  return (await base()).select<Segmento[]>(
    `SELECT pasada, inicio_s, texto FROM segmentos
      WHERE clase_id = $1
        AND pasada = (SELECT CASE WHEN EXISTS (SELECT 1 FROM segmentos WHERE clase_id = $1 AND pasada = 'final')
                                  THEN 'final' ELSE 'vivo' END)
      ORDER BY inicio_s`,
    [claseId],
  );
}

// ---------- marcas y pausas de la botonera (decisión 0005) ----------

export type TipoMarca = "importante" | "repasar";
export type Marca = { id: number; tipo: TipoMarca; inicio_s: number; fin_s: number };
export type Pausa = { inicio_s: number; fin_s: number | null };

// uno marca después de escuchar la idea: la marca abarca también los 15 segundos anteriores (H8)
const PREVIOS_S = 15;

export async function guardarMarca(claseId: number, tipo: TipoMarca, segundo: number) {
  await (await base()).execute("INSERT INTO marcas (clase_id, tipo, segundo) VALUES ($1, $2, $3)", [claseId, tipo, segundo]);
}

export async function marcasDe(claseId: number): Promise<Marca[]> {
  return (await base()).select<Marca[]>(
    "SELECT id, tipo, max(0.0, segundo - $2) AS inicio_s, segundo AS fin_s FROM marcas WHERE clase_id = $1 ORDER BY segundo, id",
    [claseId, PREVIOS_S],
  );
}

export async function pausasDe(claseId: number): Promise<Pausa[]> {
  return (await base()).select<Pausa[]>("SELECT inicio_s, fin_s FROM pausas WHERE clase_id = $1 ORDER BY inicio_s", [claseId]);
}

// ---------- resúmenes y gasto (decisión 0004) ----------

export type Resumen = {
  estado: "procesando" | "en_lote" | "listo" | "frenado" | "error";
  error: string | null;
  actualizado: string;
  usd: number; // lo que costó en total, contando reintentos
};

export type Tema = {
  id: number;
  inicio_s: number;
  fin_s: number | null; // null en el último: llega hasta el final de la clase
  titulo: string;
  es_contenido: number;
  resumen: { idea_central: string; puntos: { texto: string; ejemplo: string; inicio_s: number }[] } | null;
  error: string | null;
};

export async function resumenDe(claseId: number): Promise<{ resumen: Resumen | null; temas: Tema[] }> {
  const db = await base();
  const [resumen] = await db.select<Resumen[]>(
    `SELECT estado, error, actualizado,
            (SELECT coalesce(sum(usd), 0.0) FROM gastos WHERE clase_id = $1) AS usd
       FROM resumenes WHERE clase_id = $1`,
    [claseId],
  );
  const temas = await db.select<(Omit<Tema, "resumen"> & { resumen: string | null })[]>(
    "SELECT id, inicio_s, fin_s, titulo, es_contenido, resumen, error FROM temas WHERE clase_id = $1 ORDER BY inicio_s",
    [claseId],
  );
  return { resumen: resumen ?? null, temas: temas.map((t) => ({ ...t, resumen: t.resumen && JSON.parse(t.resumen) })) };
}

export type Gasto = { gastado: number; reservado: number; tope: number };

const SIN_TOPE = "sin"; // el mismo valor que en base.py
export const TOPE_USD = 5; // si el usuario no eligió otro (el motor usa el mismo valor en base.py)

export async function gastoDelMes(): Promise<Gasto> {
  const [g] = await (await base()).select<{ gastado: number; reservado: number; tope: string | null }[]>(
    `SELECT (SELECT coalesce(sum(usd), 0.0) FROM gastos WHERE substr(fecha, 1, 7) = $1) AS gastado,
            (SELECT coalesce(sum(estimado_usd), 0.0) FROM lotes WHERE estado != 'cerrado') AS reservado,
            (SELECT valor FROM ajustes WHERE clave = 'tope_usd') AS tope`,
    [ahora().slice(0, 7)],
  );
  return { gastado: g.gastado, reservado: g.reservado, tope: g.tope === null ? TOPE_USD : g.tope === SIN_TOPE ? Infinity : Number(g.tope) };
}

/** Infinity: sin tope. */
export const guardarTope = (usd: number) => guardarAjuste("tope_usd", usd === Infinity ? SIN_TOPE : String(usd));

// ---------- ajustes ----------

/** tope_usd, tema, acento, app_audio, preguntas_cada, telegram_hora, chat_alto, botonera (su posición) y primer_uso (el paso del wizard, o "listo"). La clave de Claude no está acá: la guarda Windows. */
export async function leerAjustes(): Promise<Record<string, string>> {
  const filas = await (await base()).select<{ clave: string; valor: string }[]>("SELECT clave, valor FROM ajustes");
  return Object.fromEntries(filas.map((f) => [f.clave, f.valor]));
}

export async function guardarAjuste(clave: string, valor: string) {
  await (await base()).execute(
    "INSERT INTO ajustes (clave, valor) VALUES ($1, $2) ON CONFLICT (clave) DO UPDATE SET valor = excluded.valor",
    [clave, valor],
  );
}

// ---------- materias (decisión 0006: tienen tabla propia, con su color y su horario) ----------

export type Idioma = "es" | "en";
export const IDIOMAS: Record<Idioma, string> = { es: "Español", en: "Inglés" };
export type Materia = { id: number; nombre: string; color: string; idioma: Idioma };

// los tres colores aprobados en la guía de estilo; la cuarta materia repite el primero
export const COLORES = ["#3DD9C5", "#FFA24C", "#F57FBF"];
export const MAX_MATERIAS = 4;

export async function listarMaterias(): Promise<Materia[]> {
  return (await base()).select<Materia[]>("SELECT id, nombre, color, idioma FROM materias ORDER BY id");
}

/** La agrega si no existe y todavía hay lugar. Devuelve false si no la pudo agregar por el máximo. */
export async function crearMateria(nombre: string, idioma: Idioma = "es"): Promise<boolean> {
  const db = await base();
  const materias = await listarMaterias();
  if (!nombre || materias.some((m) => m.nombre === nombre)) return true;
  if (materias.length >= MAX_MATERIAS) return false;
  await db.execute("INSERT INTO materias (nombre, color, idioma) VALUES ($1, $2, $3)", [nombre, COLORES[materias.length % COLORES.length], idioma]);
  return true;
}

/** Cambiar el nombre también lo cambia en sus clases, que guardan el nombre. */
export async function editarMateria(m: Materia, nombreAnterior: string) {
  const db = await base();
  await db.execute("UPDATE materias SET nombre = $1, color = $2, idioma = $3 WHERE id = $4", [m.nombre, m.color, m.idioma, m.id]);
  if (m.nombre !== nombreAnterior) await db.execute("UPDATE clases SET materia = $1 WHERE materia = $2", [m.nombre, nombreAnterior]);
}

/** Sus clases grabadas se quedan; pierde el horario, y sus eventos quedan sin materia. */
export async function borrarMateria(id: number) {
  const db = await base();
  await db.execute("DELETE FROM horarios WHERE materia_id = $1", [id]);
  await db.execute("UPDATE eventos SET materia_id = NULL WHERE materia_id = $1", [id]);
  await db.execute("DELETE FROM materias WHERE id = $1", [id]);
}

// ---------- horarios y eventos del calendario (decisión 0006) ----------

/** dia: 1 lunes ... 7 domingo. Horas 'HH:MM'; desde y hasta 'AAAA-MM-DD' (el semestre). */
export type Horario = { id: number; materia_id: number; dia: number; inicio: string; fin: string; desde: string; hasta: string };
export type TipoEvento = "clase" | "entrega" | "parcial" | "otro";
export type Evento = {
  id: number; materia_id: number | null; tipo: TipoEvento; titulo: string; fecha: string; hora: string | null; detectada_id: number | null;
};
export type FechaDetectada = {
  id: number; clase_id: number; tipo: TipoEvento; titulo: string; fecha: string; hora: string | null; inicio_s: number; cita: string;
  materia: string; dia_clase: string;
};

export async function listarHorarios(): Promise<Horario[]> {
  return (await base()).select<Horario[]>("SELECT id, materia_id, dia, inicio, fin, desde, hasta FROM horarios ORDER BY dia, inicio");
}

export async function crearHorario(h: Omit<Horario, "id">) {
  await (await base()).execute(
    "INSERT INTO horarios (materia_id, dia, inicio, fin, desde, hasta) VALUES ($1, $2, $3, $4, $5, $6)",
    [h.materia_id, h.dia, h.inicio, h.fin, h.desde, h.hasta],
  );
}

export async function borrarHorario(id: number) {
  await (await base()).execute("DELETE FROM horarios WHERE id = $1", [id]);
}

/** El semestre es uno solo: cambiarlo mueve el de todos los horarios. */
export async function cambiarSemestre(desde: string, hasta: string) {
  await guardarAjuste("semestre", `${desde}/${hasta}`);
  await (await base()).execute("UPDATE horarios SET desde = $1, hasta = $2", [desde, hasta]);
}

export async function listarEventos(): Promise<Evento[]> {
  return (await base()).select<Evento[]>(
    "SELECT id, materia_id, tipo, titulo, fecha, hora, detectada_id FROM eventos ORDER BY fecha, coalesce(hora, '')",
  );
}

export async function guardarEvento(e: Omit<Evento, "id"> & { id?: number }) {
  const db = await base();
  const valores = [e.materia_id, e.tipo, e.titulo, e.fecha, e.hora];
  if (e.id)
    await db.execute("UPDATE eventos SET materia_id = $1, tipo = $2, titulo = $3, fecha = $4, hora = $5 WHERE id = $6", [...valores, e.id]);
  else
    await db.execute(
      "INSERT INTO eventos (materia_id, tipo, titulo, fecha, hora, detectada_id, creado) VALUES ($1, $2, $3, $4, $5, $6, $7)",
      [...valores, e.detectada_id, ahora()],
    );
}

export async function borrarEvento(id: number) {
  const db = await base();
  await db.execute("DELETE FROM avisos WHERE clave LIKE $1", [`evento:${id}:%`]);
  await db.execute("DELETE FROM eventos WHERE id = $1", [id]);
}

/** Fechas dichas en clase que todavía no agregaste ni descartaste, de hoy en adelante. */
export async function fechasPendientes(hoy: string): Promise<FechaDetectada[]> {
  return (await base()).select<FechaDetectada[]>(
    `SELECT f.id, f.clase_id, f.tipo, f.titulo, f.fecha, f.hora, f.inicio_s, f.cita, c.materia, c.inicio AS dia_clase
       FROM fechas_detectadas f JOIN clases c ON c.id = f.clase_id
      WHERE f.fecha >= $1
        AND f.id NOT IN (SELECT detectada_id FROM eventos WHERE detectada_id IS NOT NULL)
        AND f.id NOT IN (SELECT detectada_id FROM fechas_descartadas)
      ORDER BY f.fecha`,
    [hoy],
  );
}

export async function descartarFecha(id: number) {
  await (await base()).execute("INSERT OR IGNORE INTO fechas_descartadas (detectada_id) VALUES ($1)", [id]);
}

/** Recordatorios: cada uno se muestra una sola vez. Devuelve true si es la primera vez que se pide. */
export async function avisarUnaVez(clave: string): Promise<boolean> {
  const r = await (await base()).execute("INSERT OR IGNORE INTO avisos (clave, enviado) VALUES ($1, $2)", [clave, ahora()]);
  return r.rowsAffected > 0;
}

/** Para "Para repasar antes de entrar": lo marcado en la última clase de una materia, con el tema donde cae. */
export async function marcasParaRepasar(materia: string): Promise<{ clase_id: number; tipo: TipoMarca; segundo: number; tema: string | null }[]> {
  return (await base()).select(
    `SELECT m.clase_id, m.tipo, max(0.0, m.segundo - $2) AS segundo,
            (SELECT titulo FROM temas t WHERE t.clase_id = m.clase_id AND t.inicio_s <= m.segundo
              AND (t.fin_s IS NULL OR m.segundo < t.fin_s) ORDER BY t.inicio_s DESC LIMIT 1) AS tema
       FROM marcas m
      WHERE m.clase_id = (SELECT max(id) FROM clases WHERE materia = $1 AND fin IS NOT NULL)
      ORDER BY m.tipo = 'repasar', m.segundo`,
    [materia, PREVIOS_S],
  );
}

/** Temas e importantes de cada clase, para "Última clase" del panel. */
export async function cuentasDeClase(claseId: number): Promise<{ temas: number; importantes: number; primero: string | null }> {
  const [r] = await (await base()).select<{ temas: number; importantes: number; primero: string | null }[]>(
    `SELECT (SELECT count(*) FROM temas WHERE clase_id = $1 AND es_contenido) AS temas,
            (SELECT count(*) FROM marcas WHERE clase_id = $1 AND tipo = 'importante') AS importantes,
            (SELECT titulo FROM temas WHERE clase_id = $1 AND es_contenido ORDER BY inicio_s LIMIT 1) AS primero`,
    [claseId],
  );
  return r;
}

// ---------- preguntas (decisión 0008) ----------

export type Pregunta = {
  id: number;
  clase_id: number;
  tema_id: number | null;
  tema: string | null;
  indice: number; // qué lugar ocupa su tema en la clase, para abrir el resumen ahí
  inicio_s: number;
  enunciado: string;
  opciones: string[];
  correcta: number;
  explicacion: string;
  voto: 1 | -1 | null;
  repasar: number;
};
/** De qué preguntar: una clase, uno de sus temas, una materia, o lo que llegó en la clase que se está dando. */
export type Alcance = { clase: number; tema?: number } | { materia: string } | { vivo: number };

/** Primero las falladas que siguen para repasar, después las nuevas y al final las que hace más que no salen. */
export async function preguntasPara(alcance: Alcance): Promise<Pregunta[]> {
  const [donde, valor] =
    "vivo" in alcance ? ["p.clase_id = $1 AND p.estado = 'sin_revisar' AND NOT EXISTS (SELECT 1 FROM respuestas WHERE pregunta_id = p.id)", alcance.vivo]
    : "materia" in alcance ? ["c.materia = $1 AND p.estado = 'vigente'", alcance.materia]
    : alcance.tema !== undefined ? ["p.tema_id = $1 AND p.estado = 'vigente'", alcance.tema]
    : ["p.clase_id = $1 AND p.estado = 'vigente'", alcance.clase];
  const filas = await (await base()).select<(Omit<Pregunta, "opciones"> & { opciones: string })[]>(
    `SELECT p.id, p.clase_id, p.tema_id, t.titulo AS tema, p.inicio_s, p.enunciado, p.opciones, p.correcta, p.explicacion, v.valor AS voto,
            (SELECT count(*) FROM temas x WHERE x.clase_id = p.clase_id AND x.es_contenido AND x.inicio_s < t.inicio_s) AS indice,
            p.id IN (SELECT pregunta_id FROM para_repasar) AS repasar,
            (SELECT max(fecha) FROM respuestas WHERE pregunta_id = p.id) AS ultima
       FROM preguntas p JOIN clases c ON c.id = p.clase_id
       LEFT JOIN temas t ON t.id = p.tema_id
       LEFT JOIN votos v ON v.pregunta_id = p.id
      WHERE ${donde} AND coalesce(v.valor, 0) != -1
      ORDER BY repasar DESC, coalesce(ultima, ''), p.clase_id, p.inicio_s, p.id`,
    [valor],
  );
  return filas.map((f) => ({ ...f, opciones: JSON.parse(f.opciones) }));
}

export type Cuestionario = {
  estado: "procesando" | "listo" | "frenado" | "error" | null; // null: nunca se pidieron
  error: string | null;
  total: number;
  repasar: number;
};

export async function cuestionarioDe(claseId: number): Promise<Cuestionario> {
  const [r] = await (await base()).select<Cuestionario[]>(
    `SELECT (SELECT estado FROM cuestionarios WHERE clase_id = $1) AS estado,
            (SELECT error FROM cuestionarios WHERE clase_id = $1) AS error,
            count(p.id) AS total, count(r.pregunta_id) AS repasar
       FROM preguntas p
       LEFT JOIN para_repasar r ON r.pregunta_id = p.id
      WHERE p.clase_id = $1 AND p.estado = 'vigente' AND p.id NOT IN (SELECT pregunta_id FROM votos WHERE valor = -1)`,
    [claseId],
  );
  return r;
}

export type TemaConPreguntas = { id: number; clase_id: number; titulo: string; dia_clase: string; cuantas: number };

export async function temasConPreguntas(materia: string): Promise<TemaConPreguntas[]> {
  return (await base()).select<TemaConPreguntas[]>(
    `SELECT t.id, t.clase_id, t.titulo, c.inicio AS dia_clase, count(*) AS cuantas
       FROM preguntas p JOIN temas t ON t.id = p.tema_id JOIN clases c ON c.id = p.clase_id
      WHERE c.materia = $1 AND p.estado = 'vigente' AND p.id NOT IN (SELECT pregunta_id FROM votos WHERE valor = -1)
      GROUP BY t.id ORDER BY c.id DESC, t.inicio_s`,
    [materia],
  );
}

/** elegida null: quedó sin responder en un simulacro, y cuenta como error. */
export async function guardarRespuestas(respuestas: { pregunta: Pregunta; elegida: number | null }[], origen: "vivo" | "estudio" | "simulacro") {
  const fecha = ahora();
  const valores = respuestas.flatMap(({ pregunta: p, elegida }) => [p.id, elegida, elegida === p.correcta ? 1 : 0, origen, fecha]);
  const filas = respuestas.map((_, i) => `(${[1, 2, 3, 4, 5].map((n) => `$${i * 5 + n}`).join(", ")})`);
  // todas en una sola orden: o quedan todas o ninguna
  await (await base()).execute(`INSERT INTO respuestas (pregunta_id, elegida, acierto, origen, fecha) VALUES ${filas.join(", ")}`, valores);
}

/** Las que bajaron de Telegram. Pueden llegar repetidas hasta que la nube las borre: cada pregunta se guarda una vez. */
export async function guardarRespuestasTelegram(respuestas: RespuestaTelegram[]) {
  const db = await base();
  for (const r of respuestas)
    await db.execute(
      `INSERT INTO respuestas (pregunta_id, elegida, acierto, origen, fecha)
       SELECT $1, $2, $3, 'telegram', $4 WHERE NOT EXISTS (SELECT 1 FROM respuestas WHERE pregunta_id = $1 AND origen = 'telegram')`,
      [r.pregunta_id, r.elegida, r.acierto ? 1 : 0, r.fecha],
    );
}

export async function votar(preguntaId: number, valor: 1 | -1 | null) {
  const db = await base();
  if (valor === null) await db.execute("DELETE FROM votos WHERE pregunta_id = $1", [preguntaId]);
  else
    await db.execute(
      `INSERT INTO votos (pregunta_id, valor, fecha) VALUES ($1, $2, $3)
       ON CONFLICT (pregunta_id) DO UPDATE SET valor = excluded.valor, fecha = excluded.fecha`,
      [preguntaId, valor, ahora()],
    );
}

// ---------- chat (decisión 0010) ----------

export type { Cita, CitaClase };
export type MensajeChat = { rol: "user" | "assistant"; texto: string; citas: Cita[] };
export type Aprendido = { id: number; titulo: string; fecha: string; puntos: { texto: string; cita: Cita | null }[] };

/** La conversación abierta de la materia, o vacía. Las cerradas se borran cuando está guardado lo aprendido. */
export async function conversacionDe(materia: string): Promise<MensajeChat[]> {
  const filas = await (await base()).select<(Omit<MensajeChat, "citas"> & { citas: string })[]>(
    `SELECT rol, texto, citas FROM chat_mensajes
      WHERE chat_id = (SELECT max(id) FROM chats WHERE materia = $1 AND abierta) ORDER BY id`,
    [materia],
  );
  return filas.map((f) => ({ ...f, citas: JSON.parse(f.citas) }));
}

export async function aprendidoDe(materia: string): Promise<Aprendido[]> {
  const filas = await (await base()).select<(Omit<Aprendido, "puntos"> & { puntos: string })[]>(
    "SELECT id, titulo, fecha, puntos FROM aprendido WHERE materia = $1 ORDER BY id DESC",
    [materia],
  );
  return filas.map((f) => ({ ...f, puntos: JSON.parse(f.puntos) }));
}

// ---------- material y glosario (decisión 0011) ----------

export type TipoMaterial = "evaluacion" | "academico";
export type Material = {
  id: number;
  tipo: TipoMaterial;
  nombre: string;
  formato: "pdf" | "pptx" | "docx";
  estado: "leyendo" | "listo" | "error";
  paginas: number | null; // null: el archivo no lo dice, o todavía no se leyó
  faltan: number[]; // las que son una imagen y no se pudieron leer
  error: string | null;
  agregado: string;
};
export type Sugerido = { termino: string; material: string };

/** Lo que entra en el "texto previo" de Whisper, contando comas (el motor usa el mismo número en audio.py). */
export const LETRAS_GLOSARIO = 420;

export async function materialesDe(materia: string): Promise<Material[]> {
  const filas = await (await base()).select<(Omit<Material, "faltan"> & { faltan: string })[]>(
    "SELECT id, tipo, nombre, formato, estado, paginas, faltan, error, agregado FROM materiales WHERE materia = $1 ORDER BY id DESC",
    [materia],
  );
  return filas.map((f) => ({ ...f, faltan: JSON.parse(f.faltan) }));
}

export async function glosarioDe(materia: string): Promise<string[]> {
  const filas = await (await base()).select<{ termino: string }[]>("SELECT termino FROM glosario WHERE materia = $1 AND en_uso ORDER BY id", [materia]);
  return filas.map((f) => f.termino);
}

/** Los que propuso Claude y todavía no se agregaron ni se descartaron. */
export async function sugeridosDe(materia: string): Promise<Sugerido[]> {
  return (await base()).select<Sugerido[]>(
    `SELECT s.termino, m.nombre AS material FROM terminos_sugeridos s JOIN materiales m ON m.id = s.material_id
      WHERE m.materia = $1 AND NOT EXISTS (SELECT 1 FROM glosario g WHERE g.materia = m.materia AND g.termino = s.termino)
      GROUP BY s.termino ORDER BY min(s.id)`,
    [materia],
  );
}

/** enUso false: lo sacó o lo descartó. Queda anotado para no volver a sugerirlo. */
export async function guardarTerminos(materia: string, terminos: string[], enUso: boolean) {
  const db = await base();
  for (const t of terminos)
    await db.execute(
      `INSERT INTO glosario (materia, termino, en_uso) VALUES ($1, $2, $3)
       ON CONFLICT (materia, termino) DO UPDATE SET termino = excluded.termino, en_uso = excluded.en_uso`,
      [materia, t, enUso ? 1 : 0],
    );
}

/** Número de clase dentro de su materia: la primera es la 1. */
export const numeroDe = (clase: Clase, clases: Clase[]) =>
  clases.filter((c) => c.materia === clase.materia && c.id <= clase.id).length;

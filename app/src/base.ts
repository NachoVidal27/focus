// Lectura de la base SQLite desde la ventana (decisión 0003).
// La app solo ESCRIBE las tablas clases, marcas y ajustes; todas las demás las escribe el motor.
import Database from "@tauri-apps/plugin-sql";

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

export async function crearClase(materia: string, app: string): Promise<number> {
  const r = await (await base()).execute("INSERT INTO clases (materia, app, inicio) VALUES ($1, $2, $3)", [
    materia,
    app,
    ahora(),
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

const TOPE_USD = 5; // si el usuario no eligió otro (el motor usa el mismo valor en base.py)

export async function gastoDelMes(): Promise<Gasto> {
  const [g] = await (await base()).select<{ gastado: number; reservado: number; tope: string | null }[]>(
    `SELECT (SELECT coalesce(sum(usd), 0.0) FROM gastos WHERE substr(fecha, 1, 7) = $1) AS gastado,
            (SELECT coalesce(sum(estimado_usd), 0.0) FROM lotes WHERE estado != 'cerrado') AS reservado,
            (SELECT valor FROM ajustes WHERE clave = 'tope_usd') AS tope`,
    [ahora().slice(0, 7)],
  );
  return { gastado: g.gastado, reservado: g.reservado, tope: g.tope === null ? TOPE_USD : Number(g.tope) };
}

export const guardarTope = (usd: number) => guardarAjuste("tope_usd", String(usd));

// ---------- ajustes ----------

/** tope_usd, tema, acento, app_audio y botonera (su posición). La clave de Claude no está acá: la guarda Windows. */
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

// ---------- materias ----------

export type Materia = { nombre: string; color: string };

// los tres colores aprobados en la guía de estilo; con más de tres materias, por ahora se repiten
const COLORES = ["#3DD9C5", "#FFA24C", "#F57FBF"];

/** Las materias salen de las clases guardadas, en el orden en que aparecieron: así cada una mantiene su color. */
export function materiasDe(clases: Clase[]): Materia[] {
  const nombres = [...new Set([...clases].sort((a, b) => a.id - b.id).map((c) => c.materia).filter(Boolean))];
  return nombres.map((nombre, i) => ({ nombre, color: COLORES[i % COLORES.length] }));
}

/** Número de clase dentro de su materia: la primera es la 1. */
export const numeroDe = (clase: Clase, clases: Clase[]) =>
  clases.filter((c) => c.materia === clase.materia && c.id <= clase.id).length;

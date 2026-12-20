// Lectura de la base SQLite desde la ventana (decisión 0003).
// La app solo ESCRIBE la tabla clases; transcripciones y segmentos los escribe el motor.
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

/** Si el motor no pudo arrancar la clase (por ejemplo, Zoom no estaba abierto), no queda registro. */
export async function borrarClase(id: number) {
  await (await base()).execute("DELETE FROM clases WHERE id = $1", [id]);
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

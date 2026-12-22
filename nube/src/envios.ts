// Lo que se manda solo. Las consultas calculan la hora local de cada usuario con su desfase, así que
// "las 9 de la mañana" es la de cada uno.
import type { Env } from "./index.ts";
import { ErrorDeTelegram, escribir, telegram } from "./telegram.ts";

const HORA_AVISO = "09:00"; // la misma que usan los recordatorios de Windows (fechas.ts en la app)
// Si la PC subió la pregunta tarde, sale apenas llega, pero no a la hora de cursar: ahí distraería.
const HASTA_PREGUNTA = "18:00";
const POR_VEZ = 20; // el plan gratis permite 50 pedidos por ejecución; lo que sobra sale a los 5 minutos

const LOCAL = "?1 + u.desfase_min * 60, 'unixepoch'"; // los argumentos de date() y strftime() para la hora del usuario

type Pregunta = {
  usuario_id: number; chat_id: number; dia: string; materia: string; enunciado: string; opciones: string; correcta: number; explicacion: string;
};
type Aviso = { usuario_id: number; chat_id: number; clave: string; titulo: string; materia: string; hora: string | null; faltan: number; marca: string; antes: string | null };

export async function enviarPendientes(env: Env, ahora: number) {
  const [preguntas, avisos] = await env.DB.batch([
    env.DB.prepare(
      `SELECT p.*, u.chat_id FROM preguntas p JOIN usuarios u ON u.id = p.usuario_id
        WHERE u.chat_id IS NOT NULL AND p.enviada IS NULL AND p.dia = date(${LOCAL}, '-1 day')
          AND strftime('%H:%M', ${LOCAL}) >= u.hora AND strftime('%H:%M', ${LOCAL}) < '${HASTA_PREGUNTA}'
        LIMIT ${POR_VEZ}`,
    ).bind(ahora),
    // "toca" es el aviso más cercano que ya corresponde: con 3 y 1, faltando 2 días toca el de 3
    env.DB.prepare(
      `SELECT *, fecha || ':' || toca AS marca, avisado AS antes FROM (
         SELECT e.*, u.chat_id, CAST(julianday(e.fecha) - julianday(date(${LOCAL})) AS INTEGER) AS faltan,
                (SELECT min(d.value) FROM json_each(e.dias) d WHERE d.value >= julianday(e.fecha) - julianday(date(${LOCAL}))) AS toca
           FROM eventos e JOIN usuarios u ON u.id = e.usuario_id
          WHERE u.chat_id IS NOT NULL AND e.fecha >= date(${LOCAL}) AND strftime('%H:%M', ${LOCAL}) >= '${HORA_AVISO}')
        WHERE toca IS NOT NULL AND avisado IS NOT fecha || ':' || toca
        LIMIT ${POR_VEZ}`,
    ).bind(ahora),
  ]);
  for (const p of preguntas.results as Pregunta[]) await enviarPregunta(env, p, ahora);
  for (const a of avisos.results as Aviso[]) await enviarAviso(env, a);
}

/** Primero se anota como enviada y después se manda: si algo se corta en el medio, se pierde una pregunta
 *  en lugar de mandar la misma cada 5 minutos. */
async function enviarPregunta(env: Env, p: Pregunta, ahora: number) {
  const esta = "WHERE usuario_id = ? AND dia = ? AND materia = ?";
  const cual = [p.usuario_id, p.dia, p.materia];
  const { meta } = await env.DB.prepare(`UPDATE preguntas SET enviada = ? ${esta} AND enviada IS NULL`).bind(ahora, ...cual).run();
  if (meta.changes === 0) return;
  const mensaje = await intentar(env, p.chat_id, () => telegram<{ poll: { id: string } }>(env, "sendPoll", {
    chat_id: p.chat_id,
    type: "quiz",
    is_anonymous: false, // si fuera anónima, Telegram no nos diría qué se respondió
    description: p.materia ? `${p.materia} · clase de ayer` : "Clase de ayer",
    question: p.enunciado,
    options: (JSON.parse(p.opciones) as string[]).map((text) => ({ text })),
    correct_option_ids: [p.correcta],
    explanation: p.explicacion,
  }), () => env.DB.prepare(`UPDATE preguntas SET enviada = NULL ${esta}`).bind(...cual).run());
  if (mensaje) await env.DB.prepare(`UPDATE preguntas SET encuesta = ? ${esta}`).bind(mensaje.poll.id, ...cual).run();
}

async function enviarAviso(env: Env, a: Aviso) {
  const anotar = (marca: string | null) =>
    env.DB.prepare("UPDATE eventos SET avisado = ? WHERE usuario_id = ? AND clave = ?").bind(marca, a.usuario_id, a.clave).run();
  await anotar(a.marca);
  const cuando = a.faltan === 0 ? "hoy" : a.faltan === 1 ? "mañana" : `en ${a.faltan} días`;
  const detalle = [a.materia, a.hora && `a las ${a.hora}`].filter(Boolean).join(", ");
  await intentar(env, a.chat_id, () => escribir(env, a.chat_id, `📅 ${a.titulo}: ${cuando}${detalle ? `\n${detalle}` : ""}`), () => anotar(a.antes));
}

/** Un envío que falla no frena a los demás. Si es algo pasajero, se deshace la anotación y se reintenta en 5 minutos. */
async function intentar<T>(env: Env, chat: number, enviar: () => Promise<T>, deshacer: () => Promise<unknown>): Promise<T | undefined> {
  try {
    return await enviar();
  } catch (e) {
    console.error(e);
    if (!(e instanceof ErrorDeTelegram) || e.estado === 429 || e.estado >= 500) await deshacer();
    else if (e.estado === 403) await env.DB.prepare("DELETE FROM usuarios WHERE chat_id = ?").bind(chat).run(); // bloqueó el bot
  }
}

/** Nada queda para siempre: códigos vencidos, preguntas que no salieron, respuestas que Focus no vino a buscar y fechas pasadas. */
export async function limpiar(env: Env, ahora: number) {
  await env.DB.batch([
    env.DB.prepare("DELETE FROM usuarios WHERE chat_id IS NULL AND codigo_vence < ?").bind(ahora),
    env.DB.prepare("DELETE FROM preguntas WHERE dia < date(?1, 'unixepoch', '-30 days') OR (enviada IS NULL AND dia < date(?1, 'unixepoch', '-3 days'))").bind(ahora),
    env.DB.prepare("DELETE FROM eventos WHERE fecha < date(?, 'unixepoch', '-2 days')").bind(ahora),
  ]);
}

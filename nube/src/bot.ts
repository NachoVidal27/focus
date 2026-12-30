// Lo que llega desde Telegram: mensajes al bot y respuestas a los quiz.
import type { Env } from "./index.ts";
import { escribir, telegram } from "./telegram.ts";

export type Actualizacion = {
  message?: { chat: { id: number; type: string }; text?: string };
  poll_answer?: { poll_id: string; user?: { id: number }; option_ids: number[] };
  callback_query?: { id: string; data?: string; message?: { message_id: number; chat: { id: number; type: string } } };
  my_chat_member?: { chat: { id: number }; new_chat_member: { status: string } };
};

const AYUDA =
  "Soy el bot de Focus. Para conectarme, abrí Focus en tu PC, entrá a Configuración y tocá «Conectar Telegram».";

export async function atender(env: Env, a: Actualizacion) {
  if (a.poll_answer) return anotarRespuesta(env, a.poll_answer);
  if (a.callback_query) return apretarBoton(env, a.callback_query);
  if (a.my_chat_member?.new_chat_member.status === "kicked") // bloqueó el bot: se borra todo lo suyo
    return env.DB.prepare("DELETE FROM usuarios WHERE chat_id = ?").bind(a.my_chat_member.chat.id).run();
  if (a.message?.chat.type === "private" && a.message.text) return conversar(env, a.message.chat.id, a.message.text);
}

async function anotarRespuesta(env: Env, r: NonNullable<Actualizacion["poll_answer"]>) {
  if (!r.user || r.option_ids.length === 0) return;
  // en un chat privado, el número del chat es el del usuario: si alguien reenvía el quiz, las respuestas de otros no cuentan
  await env.DB.prepare(
    `UPDATE preguntas SET elegida = ?, respondida = ? WHERE encuesta = ? AND elegida IS NULL
        AND usuario_id = (SELECT id FROM usuarios WHERE chat_id = ?)`,
  ).bind(r.option_ids[0], Math.floor(Date.now() / 1000), r.poll_id, r.user.id).run();
}

const YA_NO_SIRVE = "Ese código ya no sirve. Volvé a tocar «Conectar Telegram» en Focus.";

const quienEspera = (env: Env, codigo: string) =>
  env.DB.prepare("SELECT id FROM usuarios WHERE codigo = ? AND codigo_vence > ?")
    .bind(codigo, Math.floor(Date.now() / 1000)).first<{ id: number }>();

async function conversar(env: Env, chat: number, texto: string) {
  // el enlace manda "/start CODIGO"; también sirve escribir el código a mano
  const codigo = texto.trim().match(/^(?:\/start\s+)?([0-9a-f]{16})$/i)?.[1]?.toLowerCase();
  if (codigo) return preguntarSiConecta(env, chat, codigo);
  const conectado = await env.DB.prepare("SELECT 1 FROM usuarios WHERE chat_id = ?").bind(chat).first();
  await escribir(env, chat, conectado
    ? "Ya estás conectado. Te escribo yo cuando haya una pregunta o una entrega cerca. Para desconectarme, usá la Configuración de Focus."
    : AYUDA);
}

/** Abrir el enlace no alcanza: pudo mandarlo otra persona, que quedaría escribiéndole a este chat. Por eso se confirma. */
async function preguntarSiConecta(env: Env, chat: number, codigo: string) {
  const usuario = await quienEspera(env, codigo);
  if (!usuario) return escribir(env, chat, YA_NO_SIRVE);
  const otro = await env.DB.prepare("SELECT 1 FROM usuarios WHERE chat_id = ? AND id != ?").bind(chat, usuario.id).first();
  await escribir(env, chat,
    `¿Conectar este chat con Focus?\n\nTocá «Conectar» solo si en tu PC, en Focus, ves este mismo código: ${codigo}\n\n` +
    "Si el enlace te lo mandó otra persona, tocá «Cancelar»." +
    (otro ? "\n\n⚠️ Este chat ya está conectado a otro Focus. Si seguís, esa conexión se borra." : ""),
    { reply_markup: { inline_keyboard: [[
      { text: "Conectar", callback_data: `conectar:${codigo}` }, { text: "Cancelar", callback_data: "cancelar" }]] } });
}

async function apretarBoton(env: Env, b: NonNullable<Actualizacion["callback_query"]>) {
  if (b.message?.chat.type === "private") {
    const { chat, message_id } = b.message;
    const codigo = b.data?.match(/^conectar:([0-9a-f]{16})$/)?.[1];
    // el mensaje se reemplaza por el resultado, y así se van los botones
    const text = codigo ? await conectarChat(env, chat.id, codigo) : "Cancelado: no se conectó nada.";
    await telegram(env, "editMessageText", { chat_id: chat.id, message_id, text });
  }
  // apaga el relojito del botón; si Telegram ya no lo espera, no importa
  await telegram(env, "answerCallbackQuery", { callback_query_id: b.id }).catch(console.error);
}

/** Devuelve lo que hay que contestar. */
async function conectarChat(env: Env, chat: number, codigo: string) {
  const usuario = await quienEspera(env, codigo);
  if (!usuario) return YA_NO_SIRVE;
  await env.DB.batch([
    // este chat estaba conectado a otro Focus (por ejemplo, la PC anterior): queda solo el nuevo
    env.DB.prepare("DELETE FROM usuarios WHERE chat_id = ? AND id != ?").bind(chat, usuario.id),
    env.DB.prepare("UPDATE usuarios SET chat_id = ?, codigo = NULL WHERE id = ?").bind(chat, usuario.id),
  ]);
  return "Listo, Focus quedó conectado.\n\nLa mañana siguiente a cada clase te mando una pregunta por materia, y te aviso antes de tus entregas y parciales. La hora se cambia en Focus.";
}

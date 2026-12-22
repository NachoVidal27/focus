// Lo que llega desde Telegram: mensajes al bot y respuestas a los quiz.
import type { Env } from "./index.ts";
import { escribir } from "./telegram.ts";

export type Actualizacion = {
  message?: { chat: { id: number; type: string }; text?: string };
  poll_answer?: { poll_id: string; user?: { id: number }; option_ids: number[] };
  my_chat_member?: { chat: { id: number }; new_chat_member: { status: string } };
};

const AYUDA =
  "Soy el bot de Focus. Para conectarme, abrí Focus en tu PC, entrá a Configuración y tocá «Conectar Telegram».";

export async function atender(env: Env, a: Actualizacion) {
  if (a.poll_answer) return anotarRespuesta(env, a.poll_answer);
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

async function conversar(env: Env, chat: number, texto: string) {
  // el enlace manda "/start CODIGO"; también sirve escribir el código a mano
  const codigo = texto.trim().match(/^(?:\/start\s+)?([0-9a-f]{16})$/i)?.[1]?.toLowerCase();
  const usuario = codigo
    ? await env.DB.prepare("SELECT id FROM usuarios WHERE codigo = ? AND codigo_vence > ?")
        .bind(codigo, Math.floor(Date.now() / 1000)).first<{ id: number }>()
    : null;
  if (usuario) {
    await env.DB.batch([
      // este chat estaba conectado a otro Focus (por ejemplo, la PC anterior): queda solo el nuevo
      env.DB.prepare("DELETE FROM usuarios WHERE chat_id = ? AND id != ?").bind(chat, usuario.id),
      env.DB.prepare("UPDATE usuarios SET chat_id = ?, codigo = NULL WHERE id = ?").bind(chat, usuario.id),
    ]);
    await escribir(env, chat,
      "Listo, Focus quedó conectado.\n\nLa mañana siguiente a cada clase te mando una pregunta por materia, y te aviso antes de tus entregas y parciales. La hora se cambia en Focus.");
    return;
  }
  if (codigo) return escribir(env, chat, "Ese código ya no sirve. Volvé a tocar «Conectar Telegram» en Focus.");
  const conectado = await env.DB.prepare("SELECT 1 FROM usuarios WHERE chat_id = ?").bind(chat).first();
  await escribir(env, chat, conectado
    ? "Ya estás conectado. Te escribo yo cuando haya una pregunta o una entrega cerca. Para desconectarme, usá la Configuración de Focus."
    : AYUDA);
}

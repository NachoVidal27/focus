// Hablarle a Telegram. Cada función del bot es un pedido a https://api.telegram.org (Bot API).
import type { Env } from "./index.ts";

/** estado 403: el usuario bloqueó el bot. 429 o 5xx: es pasajero, se puede reintentar. */
export class ErrorDeTelegram extends Error {
  estado: number;
  constructor(estado: number, detalle: string) {
    super(`Telegram ${estado}: ${detalle}`);
    this.estado = estado;
  }
}

export async function telegram<T>(env: Env, metodo: string, datos: object): Promise<T> {
  const r = await fetch(`https://api.telegram.org/bot${env.TELEGRAM_TOKEN}/${metodo}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(datos),
  });
  const cuerpo = await r.json<{ ok: boolean; result: T; description?: string }>().catch(() => null);
  if (!cuerpo?.ok) throw new ErrorDeTelegram(r.status, cuerpo?.description ?? "respuesta ilegible");
  return cuerpo.result;
}

export const escribir = (env: Env, chat: number, text: string, extra: object = {}) =>
  telegram(env, "sendMessage", { chat_id: chat, text, ...extra });

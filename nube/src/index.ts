// La nube mínima de Focus (decisión 0009): manda por Telegram la pregunta diaria y los recordatorios
// aunque la PC esté apagada. Cloudflare llama a este programa en dos casos:
//   fetch     -> llegó un pedido: de Focus (/conectar, /sincronizar, /desconectar) o de Telegram (/telegram)
//   scheduled -> cada 5 minutos: ¿hay algo para mandar?
import { atender, type Actualizacion } from "./bot.ts";
import { conectar, desconectar, ErrorDePedido, sincronizar } from "./focus.ts";
import { enviarPendientes, limpiar } from "./envios.ts";

export type Env = {
  DB: D1Database;
  TELEGRAM_TOKEN: string; // la clave del bot, la da @BotFather
  TELEGRAM_SECRETO: string; // Telegram lo manda en cada pedido: así sabemos que es Telegram
};

const MAX_CUERPO = 200_000;

export default {
  async fetch(pedido: Request, env: Env): Promise<Response> {
    const ruta = new URL(pedido.url).pathname;
    if (pedido.method !== "POST") return new Response("Focus", { status: ruta === "/" ? 200 : 404 });
    try {
      const texto = await pedido.text();
      if (texto.length > MAX_CUERPO) throw new ErrorDePedido(413, "El pedido es demasiado grande.");
      if (ruta === "/telegram") {
        if (pedido.headers.get("X-Telegram-Bot-Api-Secret-Token") !== env.TELEGRAM_SECRETO) return new Response(null, { status: 403 });
        await atender(env, JSON.parse(texto) as Actualizacion);
        return new Response(null);
      }
      const clave = pedido.headers.get("Authorization")?.replace(/^Bearer /, "") ?? "";
      if (ruta === "/conectar") return Response.json(await conectar(env, clave));
      if (ruta === "/sincronizar") return Response.json(await sincronizar(env, clave, texto));
      if (ruta === "/desconectar") return Response.json(await desconectar(env, clave));
      return new Response(null, { status: 404 });
    } catch (e) {
      if (e instanceof ErrorDePedido) return Response.json({ error: e.message }, { status: e.estado });
      console.error(ruta, e);
      return Response.json({ error: "Falló el servicio de Telegram de Focus." }, { status: 500 });
    }
  },

  async scheduled(tarea: { scheduledTime: number }, env: Env): Promise<void> {
    const ahora = Math.floor(tarea.scheduledTime / 1000);
    await enviarPendientes(env, ahora);
    if (new Date(tarea.scheduledTime).getUTCMinutes() < 5) await limpiar(env, ahora); // una vez por hora
  },
};

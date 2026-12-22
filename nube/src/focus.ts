// Lo que pide la app Focus. Cada Focus se identifica con una clave larga al azar que inventa él mismo;
// acá solo se guarda su huella (SHA-256), así que ni mirando la base se puede usar la de otro.
import type { Env } from "./index.ts";
import { telegram } from "./telegram.ts";

const MINUTOS_CODIGO = 15;
const MAX_ESPERANDO = 200; // cuentas sin conectar a la vez: cualquiera puede llamar a /conectar, y el plan gratis tiene límites

export class ErrorDePedido extends Error {
  estado: number;
  constructor(estado: number, mensaje: string) {
    super(mensaje);
    this.estado = estado;
  }
}

const segundos = () => Math.floor(Date.now() / 1000);
const hex = (b: ArrayBuffer | Uint8Array) => [...new Uint8Array(b)].map((x) => x.toString(16).padStart(2, "0")).join("");

async function huella(clave: string) {
  if (!/^[\w-]{40,100}$/.test(clave)) throw new ErrorDePedido(401, "Falta la clave de Focus.");
  return hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(clave)));
}

let usuarioDelBot: string | undefined; // no cambia: se pregunta una sola vez mientras el programa siga en memoria

/** Da un código de un solo uso y el enlace que abre el bot con ese código ya cargado. */
export async function conectar(env: Env, clave: string) {
  const hash = await huella(clave);
  const ahora = segundos();
  const esperando = await env.DB.prepare("SELECT count(*) AS n FROM usuarios WHERE chat_id IS NULL AND codigo_vence > ?")
    .bind(ahora).first<number>("n");
  if ((esperando ?? 0) >= MAX_ESPERANDO) throw new ErrorDePedido(429, "Hay demasiadas conexiones a la vez. Probá en unos minutos.");
  usuarioDelBot ??= (await telegram<{ username: string }>(env, "getMe", {})).username;
  const codigo = hex(crypto.getRandomValues(new Uint8Array(8)));
  await env.DB.prepare(
    `INSERT INTO usuarios (clave_hash, codigo, codigo_vence) VALUES (?, ?, ?)
     ON CONFLICT (clave_hash) DO UPDATE SET codigo = excluded.codigo, codigo_vence = excluded.codigo_vence`,
  ).bind(hash, codigo, ahora + MINUTOS_CODIGO * 60).run();
  return { bot: usuarioDelBot, codigo, enlace: `https://t.me/${usuarioDelBot}?start=${codigo}`, vence_en_s: MINUTOS_CODIGO * 60 };
}

/** Borra la cuenta y, con ella, sus preguntas y sus fechas. */
export async function desconectar(env: Env, clave: string) {
  await env.DB.prepare("DELETE FROM usuarios WHERE clave_hash = ?").bind(await huella(clave)).run();
  return {};
}

const texto = (v: unknown, max: number) => typeof v === "string" && v.length <= max;
const dia = (v: unknown) => typeof v === "string" && /^\d{4}-\d\d-\d\d$/.test(v);
const hora = (v: unknown) => typeof v === "string" && /^\d\d:\d\d$/.test(v);
const lista = (v: unknown, max: number, valido: (x: any) => boolean): v is object[] =>
  Array.isArray(v) && v.length <= max && v.every((x) => x !== null && valido(x));

function leerPedido(cuerpo: string) {
  let p: any;
  try {
    p = JSON.parse(cuerpo);
  } catch {
    p = null;
  }
  const bien =
    p && hora(p.hora) && Number.isInteger(p.desfase_min) && Math.abs(p.desfase_min) <= 900 &&
    lista(p.recibidas, 500, (c) => texto(c, 100)) &&
    lista(p.preguntas, 20, (q) =>
      dia(q.dia) && texto(q.materia, 200) && texto(q.clave, 100) && texto(q.enunciado, 300) && texto(q.explicacion, 200) &&
      lista(q.opciones, 4, (o) => texto(o, 100) && o !== "") && q.opciones.length === 4 && [0, 1, 2, 3].includes(q.correcta)) &&
    lista(p.eventos, 300, (e) =>
      dia(e.fecha) && (e.hora === null || hora(e.hora)) && texto(e.clave, 100) && texto(e.titulo, 200) && texto(e.materia, 200) &&
      lista(e.dias, 20, (d) => Number.isInteger(d) && d > 0 && d <= 60));
  if (!bien) throw new ErrorDePedido(400, "No entiendo lo que mandó Focus. Puede que haga falta actualizarlo.");
  return p as { hora: string; desfase_min: number; recibidas: string[]; preguntas: object[]; eventos: object[] };
}

/**
 * Focus manda todo lo pendiente y acá se reemplaza: no hay que ir contando qué cambió. Devuelve las respuestas
 * que llegaron. Recién se borran cuando Focus confirma, en el pedido siguiente, que las guardó ("recibidas").
 */
export async function sincronizar(env: Env, clave: string, cuerpo: string) {
  const hash = await huella(clave);
  const usuario = await env.DB.prepare("SELECT id, chat_id FROM usuarios WHERE clave_hash = ?").bind(hash)
    .first<{ id: number; chat_id: number | null }>();
  if (!usuario) throw new ErrorDePedido(401, "Este Focus no está conectado a Telegram.");
  if (usuario.chat_id === null) return { conectado: false, respuestas: [] };
  const p = leerPedido(cuerpo);
  const { id } = usuario;
  const db = env.DB;
  const resultados = await db.batch<{ clave: string; elegida: number; respondida: number }>([
    db.prepare("UPDATE usuarios SET hora = ?, desfase_min = ? WHERE id = ?").bind(p.hora, p.desfase_min, id),
    db.prepare("DELETE FROM preguntas WHERE usuario_id = ? AND (enviada IS NULL OR (elegida IS NOT NULL AND clave IN (SELECT value FROM json_each(?))))")
      .bind(id, JSON.stringify(p.recibidas)),
    // si ya se mandó una de esa materia por ese día, la nueva se ignora
    db.prepare(
      `INSERT OR IGNORE INTO preguntas (usuario_id, dia, materia, clave, enunciado, opciones, correcta, explicacion)
       SELECT ?, value ->> 'dia', value ->> 'materia', value ->> 'clave', value ->> 'enunciado', value -> 'opciones',
              value ->> 'correcta', value ->> 'explicacion' FROM json_each(?)`,
    ).bind(id, JSON.stringify(p.preguntas)),
    db.prepare("DELETE FROM eventos WHERE usuario_id = ? AND clave NOT IN (SELECT value ->> 'clave' FROM json_each(?))")
      .bind(id, JSON.stringify(p.eventos)),
    // "WHERE true": sin eso SQLite confunde el ON CONFLICT con un JOIN
    db.prepare(
      `INSERT INTO eventos (usuario_id, clave, titulo, materia, fecha, hora, dias)
       SELECT ?, value ->> 'clave', value ->> 'titulo', value ->> 'materia', value ->> 'fecha', value ->> 'hora', value -> 'dias'
         FROM json_each(?) WHERE true
       ON CONFLICT (usuario_id, clave) DO UPDATE SET titulo = excluded.titulo, materia = excluded.materia,
         fecha = excluded.fecha, hora = excluded.hora, dias = excluded.dias`,
    ).bind(id, JSON.stringify(p.eventos)),
    db.prepare("SELECT clave, elegida, respondida FROM preguntas WHERE usuario_id = ? AND elegida IS NOT NULL").bind(id),
  ]);
  return { conectado: true, respuestas: resultados.at(-1)!.results };
}

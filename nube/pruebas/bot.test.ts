// Prueba la nube completa en la PC, con una base D1 local y un Telegram de mentira: no manda nada de verdad.
//   npm test
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { after, before, beforeEach, test } from "node:test";
import { getPlatformProxy } from "wrangler";
import nube from "../src/index.ts";

const CLAVE = "a".repeat(43), OTRA = "b".repeat(43);
const NACHO = 111;
const hora = (texto: string) => ({ scheduledTime: Date.parse(texto) }); // con zona, por ejemplo 2026-12-22T09:00-03:00

let env: any, cerrar: () => Promise<void>;
let enviados: { metodo: string; datos: any }[];
let falla: number | null;
const fetchReal = globalThis.fetch;

before(async () => {
  const local = await getPlatformProxy<any>({ configPath: "pruebas/wrangler.jsonc", persist: false });
  env = { DB: local.env.DB, TELEGRAM_TOKEN: "token", TELEGRAM_SECRETO: "secreto" };
  cerrar = local.dispose;
  const sql = readFileSync("migrations/0001_inicial.sql", "utf8").replace(/--.*$/gm, "");
  for (const orden of sql.split(";").map((o) => o.trim()).filter(Boolean)) await env.DB.prepare(orden).run();
  globalThis.fetch = (async (url: any, opciones: any) => {
    if (!String(url).startsWith("https://api.telegram.org/")) return fetchReal(url, opciones);
    const metodo = String(url).split("/").at(-1)!;
    const datos = JSON.parse(opciones.body);
    if (metodo === "getMe") return Response.json({ ok: true, result: { username: "FocusBot" } });
    if (falla) return Response.json({ ok: false, description: "falla" }, { status: falla });
    enviados.push({ metodo, datos });
    return Response.json({ ok: true, result: { poll: { id: `quiz-${enviados.length}` } } });
  }) as any;
});
after(async () => { globalThis.fetch = fetchReal; await cerrar(); });
beforeEach(async () => {
  enviados = [];
  falla = null;
  await env.DB.prepare("DELETE FROM usuarios").run();
});

async function focus(ruta: string, cuerpo: object = {}, clave = CLAVE) {
  const r = await nube.fetch(new Request(`https://focus.dev/${ruta}`, {
    method: "POST", headers: { Authorization: `Bearer ${clave}` }, body: JSON.stringify(cuerpo) }), env);
  return { estado: r.status, ...(await r.json() as any) };
}
const telegram = (cuerpo: object, secreto = "secreto") => nube.fetch(new Request("https://focus.dev/telegram", {
  method: "POST", headers: { "X-Telegram-Bot-Api-Secret-Token": secreto }, body: JSON.stringify(cuerpo) }), env);
const escribir = (text: string, id = NACHO) => telegram({ message: { chat: { id, type: "private" }, text } });
const apretar = (data: string, id = NACHO) =>
  telegram({ callback_query: { id: "cb", data, message: { message_id: 5, chat: { id, type: "private" } } } });
const responder = (encuesta: string, opcion: number, id = NACHO) =>
  telegram({ poll_answer: { poll_id: encuesta, user: { id }, option_ids: [opcion] } });

async function conectado(clave = CLAVE, chat = NACHO) {
  const { codigo } = await focus("conectar", {}, clave);
  await escribir(`/start ${codigo}`, chat);
  await apretar(`conectar:${codigo}`, chat);
  enviados = [];
}
const pregunta = (cambios = {}) => ({ dia: "2026-12-21", materia: "Bases", clave: "7-x", enunciado: "¿Qué evita la 3FN?",
  opciones: ["Una", "Dos", "Tres", "Cuatro"], correcta: 2, explicacion: "Porque sí.", ...cambios });
const evento = (cambios = {}) => ({ clave: "e1", titulo: "Entrega TP3", materia: "Bases", fecha: "2026-12-24", hora: "23:59", dias: [3, 1], ...cambios });
const pedido = (cambios = {}) => ({ hora: "09:00", desfase_min: -180, preguntas: [], eventos: [], recibidas: [], ...cambios });
const cron = (cuando: string) => nube.scheduled(hora(cuando), env);

test("conectar: el enlace vincula el chat al confirmar, una sola vez", async () => {
  const c = await focus("conectar");
  assert.equal(c.enlace, `https://t.me/FocusBot?start=${c.codigo}`);
  assert.equal((await focus("sincronizar", pedido())).conectado, false);
  await escribir(`/start ${c.codigo}`);
  assert.match(enviados[0].datos.text, new RegExp(c.codigo)); // para compararlo con el que se ve en Focus
  assert.equal((await focus("sincronizar", pedido())).conectado, false); // abrir el enlace todavía no conecta
  await apretar(enviados[0].datos.reply_markup.inline_keyboard[0][0].callback_data);
  assert.deepEqual(enviados.slice(1).map((e) => e.metodo), ["editMessageText", "answerCallbackQuery"]);
  assert.match(enviados[1].datos.text, /quedó conectado/);
  assert.equal((await focus("sincronizar", pedido())).conectado, true);
  await escribir(c.codigo, 222); // el código ya se usó
  assert.match(enviados[3].datos.text, /ya no sirve/);
  await apretar(`conectar:${c.codigo}`, 222); // tampoco con el botón
  assert.match(enviados[4].datos.text, /ya no sirve/);
});

test("un enlace ajeno no cambia nada si no se confirma", async () => {
  await conectado();
  const { codigo } = await focus("conectar", {}, OTRA);
  await escribir(`/start ${codigo}`);
  assert.match(enviados[0].datos.text, /ya está conectado a otro Focus/);
  await apretar("cancelar");
  assert.match(enviados[1].datos.text, /Cancelado/);
  assert.equal((await focus("sincronizar", pedido())).conectado, true);
  assert.equal((await focus("sincronizar", pedido(), OTRA)).conectado, false);
});

test("sin la clave o sin el secreto no se entra", async () => {
  await conectado();
  assert.equal((await focus("sincronizar", pedido(), OTRA)).estado, 401);
  assert.equal((await focus("conectar", {}, "corta")).estado, 401);
  assert.equal((await telegram({}, "otro")).status, 403);
});

test("la pregunta sale a la mañana siguiente, una sola vez", async () => {
  await conectado();
  await focus("sincronizar", pedido({ preguntas: [pregunta(), pregunta({ materia: "Redes", clave: "8-x" })] }));
  await cron("2026-12-21T23:30-03:00"); // la noche de la clase
  await cron("2026-12-22T00:30-03:00");
  await cron("2026-12-22T08:55-03:00");
  assert.equal(enviados.length, 0);
  await cron("2026-12-22T09:00-03:00");
  await cron("2026-12-22T09:05-03:00");
  assert.equal(enviados.length, 2); // una por materia
  const { datos } = enviados[0];
  assert.equal(datos.description, "Bases · clase de ayer");
  assert.deepEqual(datos.correct_option_ids, [2]);
  assert.equal(datos.is_anonymous, false);
});

test("si la PC la subió tarde sale al llegar, pero no a la hora de cursar ni otro día", async () => {
  await conectado();
  await focus("sincronizar", pedido({ preguntas: [pregunta()] }));
  await cron("2026-12-22T18:00-03:00");
  await cron("2026-12-23T09:00-03:00");
  assert.equal(enviados.length, 0);
  await cron("2026-12-22T15:20-03:00");
  assert.equal(enviados.length, 1);
});

test("la respuesta llega a Focus y se borra recién cuando la confirma", async () => {
  await conectado();
  const datos = pedido({ preguntas: [pregunta()] });
  await focus("sincronizar", datos);
  await cron("2026-12-22T09:00-03:00");
  await responder("quiz-1", 0, 999); // alguien más, sobre un quiz reenviado
  assert.deepEqual((await focus("sincronizar", datos)).respuestas, []);
  await responder("quiz-1", 2);
  await responder("quiz-1", 1);
  const { respuestas } = await focus("sincronizar", datos);
  assert.equal(respuestas.length, 1);
  assert.deepEqual([respuestas[0].clave, respuestas[0].elegida], ["7-x", 2]);
  assert.equal((await focus("sincronizar", datos)).respuestas.length, 1); // todavía no la confirmó
  assert.deepEqual((await focus("sincronizar", pedido({ recibidas: ["7-x"] }))).respuestas, []);
  assert.equal(await env.DB.prepare("SELECT count(*) AS n FROM preguntas").first("n"), 0);
});

test("recordatorios: 3 y 1 días antes, desde las 9, sin repetir", async () => {
  await conectado();
  const datos = pedido({ eventos: [evento()] });
  await focus("sincronizar", datos);
  for (const cuando of ["20T10:00", "21T08:55", "21T09:00", "21T15:00", "22T09:00", "23T09:00", "24T09:00", "25T09:00"]) {
    await cron(`2026-12-${cuando}-03:00`);
    await focus("sincronizar", datos); // volver a sincronizar no lo repite
  }
  assert.deepEqual(enviados.map((e) => e.datos.text), [
    "📅 Entrega TP3: en 3 días\nBases, a las 23:59", "📅 Entrega TP3: mañana\nBases, a las 23:59"]);
});

test("si se corre la fecha se avisa de nuevo, y si se borra el evento no se avisa", async () => {
  await conectado();
  await focus("sincronizar", pedido({ eventos: [evento({ hora: null, materia: "" })] }));
  await cron("2026-12-23T09:00-03:00");
  await focus("sincronizar", pedido({ eventos: [evento({ fecha: "2026-12-26" })] }));
  await cron("2026-12-23T09:05-03:00");
  assert.equal(enviados[0].datos.text, "📅 Entrega TP3: mañana");
  assert.equal(enviados.length, 2);
  await focus("sincronizar", pedido());
  await cron("2026-12-25T09:00-03:00");
  assert.equal(enviados.length, 2);
});

test("si Telegram falla un rato se reintenta; si bloquearon el bot se borra todo", async () => {
  await conectado();
  await focus("sincronizar", pedido({ preguntas: [pregunta()], eventos: [evento()] }));
  falla = 502;
  await cron("2026-12-22T09:00-03:00");
  falla = null;
  await cron("2026-12-22T09:05-03:00");
  assert.equal(enviados.length, 2);
  falla = 403;
  await cron("2026-12-23T09:00-03:00");
  for (const tabla of ["usuarios", "preguntas", "eventos"])
    assert.equal(await env.DB.prepare(`SELECT count(*) AS n FROM ${tabla}`).first("n"), 0);
  assert.equal((await focus("sincronizar", pedido())).estado, 401);
});

test("cada uno recibe lo suyo, y conectar otro Focus reemplaza al anterior", async () => {
  await conectado();
  await conectado(OTRA, 222);
  await focus("sincronizar", pedido({ preguntas: [pregunta()] }), OTRA);
  await cron("2026-12-22T09:00-03:00");
  assert.deepEqual(enviados.map((e) => e.datos.chat_id), [222]);
  await conectado(CLAVE, 222);
  assert.equal((await focus("sincronizar", pedido(), OTRA)).estado, 401);
  await focus("desconectar");
  assert.equal(await env.DB.prepare("SELECT count(*) AS n FROM usuarios").first("n"), 0);
});

test("rechaza lo que Telegram no aceptaría, y la limpieza borra lo viejo", async () => {
  await conectado();
  assert.equal((await focus("sincronizar", pedido({ preguntas: [pregunta({ explicacion: "x".repeat(201) })] }))).estado, 400);
  await focus("sincronizar", pedido({ preguntas: [pregunta()], eventos: [evento()] }));
  await cron("2026-12-27T03:00-03:00");
  for (const tabla of ["preguntas", "eventos"]) assert.equal(await env.DB.prepare(`SELECT count(*) AS n FROM ${tabla}`).first("n"), 0);
});

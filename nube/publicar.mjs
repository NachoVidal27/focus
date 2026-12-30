// Publica el bot en tu cuenta de Cloudflare y lo conecta con Telegram:  npm run publicar
// Se puede repetir: la primera vez crea todo; las siguientes solo sube los cambios.
import { spawnSync } from "node:child_process";
import { randomBytes } from "node:crypto";
import { existsSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { createInterface } from "node:readline/promises";

const REGISTRO = join(tmpdir(), `focus-publicar-${process.pid}.ndjson`); // wrangler anota ahí la dirección publicada

function wrangler(argumentos, { entrada, puedeFallar } = {}) {
  const r = spawnSync(`npx wrangler ${argumentos}`, {
    shell: true, // en Windows, npx es un .cmd
    stdio: [entrada === undefined ? "inherit" : "pipe", "inherit", "inherit"],
    input: entrada,
    env: { ...process.env, WRANGLER_OUTPUT_FILE_PATH: REGISTRO },
  });
  if (r.status !== 0 && !puedeFallar) throw new Error(`Falló "wrangler ${argumentos}". El motivo está más arriba.`);
  return r.status === 0;
}

async function telegram(token, metodo, datos = {}) {
  const r = await fetch(`https://api.telegram.org/bot${token}/${metodo}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos),
  });
  const cuerpo = await r.json();
  if (!cuerpo.ok) throw new Error(`Telegram no aceptó "${metodo}": ${cuerpo.description}`);
  return cuerpo.result;
}

async function publicar() {
  const primeraVez = !existsSync("publicado.json");
  const consola = createInterface({ input: process.stdin, output: process.stdout });
  const token = (await consola.question(
    `Token del bot, el que te dio @BotFather${primeraVez ? "" : " (Enter para dejar el que ya está)"}: `)).trim();
  consola.close();
  if (!token && primeraVez) throw new Error("La primera vez hace falta el token.");
  if (token) console.log(`Bot: @${(await telegram(token, "getMe")).username}`);

  console.log("\n1. Tu cuenta de Cloudflare");
  if (!wrangler("whoami --json", { puedeFallar: true })) wrangler("login");
  console.log("\n2. La base de datos");
  if (!readFileSync("wrangler.jsonc", "utf8").includes("database_id")) wrangler("d1 create focus --binding DB --update-config");
  wrangler("d1 migrations apply DB --remote");
  console.log("\n3. El programa");
  wrangler("deploy");
  const direccion = readFileSync(REGISTRO, "utf8").trim().split("\n").map((l) => JSON.parse(l))
    .filter((l) => l.type === "deploy").at(-1)?.targets?.find((t) => t.startsWith("https://"));
  if (!direccion) throw new Error("No encontré la dirección que asignó Cloudflare.");

  if (token) {
    console.log("\n4. Las claves y el aviso a Telegram");
    const secreto = randomBytes(32).toString("hex");
    wrangler("secret put TELEGRAM_TOKEN", { entrada: token });
    wrangler("secret put TELEGRAM_SECRETO", { entrada: secreto });
    await telegram(token, "setWebhook", {
      url: `${direccion}/telegram`, secret_token: secreto, allowed_updates: ["message", "poll_answer", "callback_query", "my_chat_member"],
    });
  }
  writeFileSync("publicado.json", `${JSON.stringify({ direccion }, null, 2)}\n`);
  console.log(`\nListo: ${direccion}\nReiniciá Focus y tocá «Conectar Telegram» en Configuración.`);
}

try {
  await publicar();
} catch (e) {
  console.error(`\n${e.message}`);
  process.exitCode = 1;
} finally {
  rmSync(REGISTRO, { force: true });
}

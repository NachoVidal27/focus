# El bot de Telegram de Focus

Manda la pregunta diaria y los recordatorios con la PC apagada. El porqué de cada cosa está en la [decisión 0009](../docs/decisiones/0009-telegram.md).

## Publicarlo (una sola vez, unos minutos)

Un tester no hace nada de esto: solo toca "Conectar Telegram" en Focus.

1. **Crear el bot.** En Telegram, abrí [@BotFather](https://t.me/BotFather), mandale `/newbot` y elegí un nombre y un usuario terminado en `bot`. Te da un *token*: es la clave del bot, no la compartas ni la subas al repo.
2. **Crear la cuenta de Cloudflare**, gratis: https://dash.cloudflare.com/sign-up
3. **Publicar**, desde esta carpeta:

   ```powershell
   npm install
   npm run publicar
   ```

   Pide el token, abre el navegador para que autorices tu cuenta de Cloudflare y después crea la base, sube el programa y le dice a Telegram adónde avisar. Si pregunta por un subdominio de `workers.dev`, elegí el que quieras.
4. **Reiniciar Focus** y tocar "Conectar Telegram" en Configuración.

Cambian dos archivos que sí van al repo: `wrangler.jsonc` (el identificador de la base) y `publicado.json` (la dirección). Ninguno es secreto. El token queda guardado solo en Cloudflare.

Para subir cambios más adelante: `npm run publicar` otra vez, y Enter cuando pida el token. Si cambió la lista `allowed_updates` de `publicar.mjs` (qué le avisa Telegram al bot), hay que pegar el token: sin él, Telegram sigue con la lista anterior.

## Archivos

| Archivo | Qué hace |
|---|---|
| `src/index.ts` | La entrada: a quién le toca cada pedido |
| `src/focus.ts` | Lo que pide la app: conectar, sincronizar, desconectar |
| `src/bot.ts` | Lo que llega de Telegram: mensajes y respuestas |
| `src/envios.ts` | Lo que se manda solo, cada 5 minutos |
| `migrations/` | Las tablas |

`npm test` prueba todo en la PC, con una base local y un Telegram simulado. Necesita Node 22.18 o posterior.

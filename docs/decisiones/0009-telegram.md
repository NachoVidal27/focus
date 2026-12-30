# 0009 · Pregunta diaria y recordatorios por Telegram

Decidido por Nacho el 2026-12-22. Cubre la historia H16 y la parte de Telegram de la H27.

## 1. Cuántas preguntas y cuándo

| Opción | A favor | En contra |
|---|---|---|
| **Una por materia vista** (elegida) | Ninguna materia queda sin repaso. | Algún día son dos mensajes. |
| Una sola en total | Lo más liviano. | Con dos materias en el día, una queda afuera. |

- Llega **la mañana siguiente** a la clase, nunca esa misma noche: las clases son nocturnas y recién terminadas no hace falta repasarlas. Sale a las 9:00 y se puede elegir entre las 7:00 y las 12:00.
- Si la PC la subió más tarde (por ejemplo, porque se apagó apenas terminó la clase), sale al llegar, hasta las 18:00. Después no: caería a la hora de cursar.
- Si no se responde, no se insiste. La pregunta sigue en el cuestionario.
- Orden para elegirla: la de un momento marcado 🔁, después las falladas y después las que nunca salieron.

## 2. Si el día anterior no hubo clase

| Opción | A favor | En contra |
|---|---|---|
| Una fallada que siga "para repasar" | Mantiene el hábito. | Amplía la regla de preguntar solo lo recién visto. |
| **No llega nada** (elegida) | Cada mensaje es sobre la clase de ayer. | Pasan días sin repaso. |

## 3. Formato

| Opción | A favor | En contra |
|---|---|---|
| Mensaje con botones A, B, C y D | Entra la explicación completa. | Las opciones se leen en el texto, no en el botón. |
| **Quiz de Telegram** (elegida) | Es el formato propio de Telegram: se toca la opción y marca la correcta. | Límites: 300 caracteres la pregunta, 100 cada opción y 200 la explicación. |

Cómo se resuelven los límites: a Claude se le piden opciones de hasta 90 caracteres y una primera frase de la explicación que alcance sola. En Telegram va lo que entre de la explicación, cortada en una oración; en Focus se ve entera. Una pregunta con opciones más largas (las hay de antes de este cambio) no se manda por Telegram.

## 4. De quién es el bot

| Opción | A favor | En contra |
|---|---|---|
| **Uno solo, de Nacho, para todos** (elegida) | Un tester toca "Conectar Telegram" y listo. | Sus preguntas y fechas pasan por la cuenta de Cloudflare de Nacho. |
| Cada uno crea el suyo | Nadie comparte datos. | Cada tester tendría que armar un bot y una cuenta de Cloudflare. |

## 5. Qué queda en la nube

Solo lo pendiente (elegida, frente a guardar todo el historial): una pregunta por materia, las fechas que vienen, el número del chat y la hora elegida. Cada respuesta se borra cuando Focus confirma que la guardó, o a los 30 días. Al desconectar, o si se bloquea el bot, se borra todo lo de esa cuenta. Nunca sube la transcripción.

## 6. Cómo está hecho

```
Focus (motor de Python) ──sube preguntas y fechas──▶ Worker + D1 ──quiz y recordatorios──▶ Telegram
                        ◀──baja las respuestas──────             ◀──lo que tocaste───────
```

- **Worker** (`nube/`, TypeScript): un programa que Cloudflare despierta cuando llega un pedido o cada 5 minutos. No hay un servidor prendido. **D1** es su base, también SQLite.
- **Conectar:** Focus inventa una clave al azar y la guarda en el Administrador de credenciales de Windows; la nube solo guarda su huella. Un código de un solo uso, que vence a los 15 minutos, une esa clave con el chat. Abrir el enlace no alcanza: el bot muestra el código y pide confirmar con un botón, porque el enlace pudo mandarlo otra persona.
- **Sincronizar:** el motor (`motor/telegram.py`) sube todo lo pendiente cada 10 minutos y cuando algo cambia. La nube lo reemplaza entero, así no hay que ir contando qué cambió.
- **Respuestas:** las baja Python, pero las escribe la app en `respuestas`, con origen `telegram` (regla de la decisión 0003). No hizo falta una migración.
- **Sin repetidos:** la nube anota "enviada" antes de enviar. Si algo se corta justo ahí se pierde un mensaje, que es mejor que recibir el mismo cada 5 minutos.
- **Recordatorios:** desde las 9:00, con los días elegidos en Ajustes. Llegan en Windows y en Telegram.

## Límite conocido

La PC tiene que quedar prendida después de clase hasta que estén la transcripción final y las preguntas. Si se apaga antes, se suben la próxima vez que se prenda.

## Pendiente

- Probar con el bot real: hasta ahora se probó con un Telegram simulado.
- 👍 y 👎 desde Telegram.
- El instalador tiene que incluir `nube/publicado.json`.

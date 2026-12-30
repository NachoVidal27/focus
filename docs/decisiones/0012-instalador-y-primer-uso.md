# 0012 · Instalador y primer uso

Decidido por Nacho el 2026-12-29. Reemplaza la guía `SETUP.md` como camino para quien solo quiere usar Focus; la guía queda para quien quiera correrlo desde el código.

## Decisiones

| Tema | Elegida | Alternativa y por qué no |
|---|---|---|
| Cómo llega a otra PC | Instalador de Windows más un wizard dentro de la app | Clonar el repo con `SETUP.md`: pide instalar uv, Node, Rust y Visual Studio. |
| Python | PyInstaller en modo carpeta, dentro del instalador (`empaquetado/`) | Que lo instale el usuario. |
| Modelos (1,2 GB) | Se bajan en el primer uso, mientras se completa el wizard | Meterlos en el instalador: pesaría más de 1 GB en cada versión. |
| Clave de Claude | Se puede cargar después | Obligarla: sin clave igual se graba y se transcribe. |
| Firma digital | Sin firma por ahora | Cuesta plata o trámites; mientras tanto Windows muestra una advertencia al instalar. |
| Modelos al desinstalar | Se borran: ocupan 1,2 GB y se pueden volver a bajar | Dejarlos: quien reinstala no espera la descarga, pero quien se va deja 1,2 GB ocupados sin saberlo. Al actualizar no se tocan, y las clases quedan salvo que se marque la casilla. |
| Versiones nuevas | A mano | Actualización automática: más adelante. |

## Cómo funciona

- **El wizard aparece una sola vez**, si no hay clases ni materias. El paso queda en el ajuste `primer_uso`: si se cierra Focus a la mitad, sigue desde ahí.
- **Los modelos se bajan en orden de utilidad:** el chico primero, así ya se puede transcribir en vivo; después el del chat y al final el grande. Una clase que termina antes de que llegue el grande queda guardada y se procesa sola.
- **La prueba de audio** usa las mismas piezas que una clase durante 10 segundos. No guarda el audio ni el texto.
- **El tope de gasto se pregunta:** se puede elegir un monto o seguir sin tope. Si no se elige nada queda en 5 dólares por mes.
- **El saldo de la cuenta de Claude no se comprueba** al cargar la clave, porque habría que hacer un pedido pago. Si falta, se avisa al usarla.
- **"Focus Prueba"** (`armar.ps1 -Prueba`) se instala aparte: tiene su base, sus modelos y sus claves.

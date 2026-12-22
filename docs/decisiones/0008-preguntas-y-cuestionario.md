# 0008 · Preguntas en vivo y cuestionario

Decidido por Nacho el 2026-12-22. Cubre las historias H13 a H17, sin la pregunta diaria de Telegram, que va en otro bloque.

## 1. Cuándo se crean las preguntas del cuestionario

| Opción | A favor | En contra |
|---|---|---|
| **Al terminar cada clase, y quedan guardadas** (elegida) | El cuestionario abre al instante, y se sabe cuáles fallaste. | Se paga también por clases que no repases. |
| Cada vez que pedís un cuestionario | Preguntas siempre nuevas. | Hay que esperar, se paga cada vez y no se puede seguir una pregunta fallada. |

Son unas 4 por tema. Con "Generar más preguntas" se piden otras, y Claude recibe las que ya hay para no repetirlas.

## 2. Quién las escribe

| Opción | A favor | En contra |
|---|---|---|
| **Haiku, leyendo la transcripción** (elegida) | Unos 0,50 dólares al mes. | Puede dar preguntas menos finas que Sonnet. |
| Sonnet, leyendo la transcripción | Mejores opciones incorrectas. | Varias veces más caro. |
| Haiku, leyendo solo el resumen | Lo más barato. | Pierde los ejemplos y las aclaraciones del docente. |

## 3. Las preguntas en vivo

- Cada clase arranca con las preguntas apagadas. Se activan con un clic en la botonera.
- El intervalo se elige una vez en Ajustes: 5, 10, 15 o 20 minutos (15 por defecto). Son 2 preguntas por aviso.
- El reloj cuenta lo transcripto: en una pausa o un silencio no avanza. Si hubo charla o poco contenido, no se pregunta nada.

| Dónde se responden | A favor | En contra |
|---|---|---|
| En una ventanita sobre Zoom | No se sale de la clase. | Tapa parte de la clase y es otra pantalla para mantener. |
| **En la ventana de Focus** (elegida) | Una sola pantalla de preguntas, con lugar para la explicación. | Tapa Zoom mientras respondés. |

El aviso aparece abajo a la derecha durante 20 segundos. Al terminar de responder, Focus se minimiza y se vuelve a la clase. Las que no respondas quedan para el cuestionario.

La transcripción en vivo se equivoca más que la final (decisión 0001). Por eso, al terminar la clase, Haiku compara esas preguntas con la transcripción final: corrige las que tienen un error y descarta las que no se sostienen.

## 4. Cuestionario

- **Estudio:** una pregunta por pantalla, con la explicación al responder. Rondas de hasta 10.
- **Simulacro:** se eligen temas y cantidad. Hay 2 minutos y medio por pregunta, se entrega solo al llegar a cero y se corrige al final. Se aprueba con 70%.
- **Para repasar:** una pregunta fallada sale primero hasta que la aciertes *otro día*. Acertarla enseguida solo muestra que recordás la respuesta que acabás de leer.
- **👎** saca la pregunta. Los votos se le pasan a Claude como ejemplos la próxima vez, separados por materia.
- Una pregunta sin responder en un simulacro cuenta como error. Si salís antes de entregar, no se guarda nada.

## 5. Cómo está hecho

- La migración 0006 agrega cuatro tablas. Python escribe `preguntas` y `cuestionarios`; la app escribe `respuestas` y `votos` (regla de la decisión 0003). "Para repasar" no se guarda: es una vista que lo calcula a partir de las respuestas.
- Las preguntas se crean en un hilo propio de Python (`motor/preguntas.py`), para no frenar la transcripción.
- Cada tema se guarda apenas termina. Si algo falla, al reintentar se pide solo lo que falta.
- Respeta el tope mensual: antes de cada pedido se estima el costo, y si se pasa, frena y avisa.
- Cada respuesta guarda fecha y origen. `telegram` ya es un origen válido, para no cambiar la tabla cuando llegue ese bloque.
- Con la app de la clase cerrada, la botonera esconde el botón de preguntas: no hay de qué preguntar y el rótulo necesita el lugar.

## Pendiente

- Comparar Haiku con Sonnet en una clase real.
- Probar en una clase real de Zoom.
- Sonido de los avisos y pregunta diaria por Telegram.

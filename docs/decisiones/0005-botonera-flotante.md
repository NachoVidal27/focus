# 0005 · Botonera flotante, marcas y pausa

- **Estado:** construida y probada en la app real con audio en silencio. Falta probarla en una clase de Zoom.
- **Fecha:** 2026-12-21
- **Historias:** H8 a H10, H12 y "Terminar la clase". H11 (preguntas en vivo) espera a que existan las preguntas.

## 1. Una segunda ventana, sin lógica propia

| Opción | A favor | En contra |
|---|---|---|
| **Otra ventana de la misma app** (elegida) | Reusa React y los íconos. Flota sobre Zoom mientras la principal está minimizada. | Hay que pasarle el estado por mensajes. |
| Achicar la ventana principal | Una sola ventana. | No se puede mirar la biblioteca y tener la botonera a la vez. |

La ventana principal lleva la cuenta de todo. La botonera dibuja lo que recibe y avisa qué botón se apretó: no usa la base ni el motor. Tiene su propio archivo de permisos (`capabilities/botonera.json`), sin acceso a la base.

- No toma el foco: apretar un botón no saca a Zoom de adelante.
- Es transparente y más grande que la píldora, para que entren los carteles. Lo que sobra deja pasar los clics.
- No usa el vidrio Acrylic del mockup: Windows lo aplica a la ventana entera y quedaría un rectángulo detrás de la píldora. Va un gris casi opaco.

## 2. La marca guarda cuándo se apretó

Uno marca después de escuchar la idea, así que la marca abarca los 15 segundos anteriores (H8). En la base queda el segundo en que se apretó; los 15 se restan al mostrarla. Si mañana conviene otro número, no hay que tocar lo guardado.

## 3. La pausa reemplaza el audio por silencio

| Opción | A favor | En contra |
|---|---|---|
| **Poner silencio en lugar del audio** (elegida) | Los minutos no se corren. Lo dicho no llega ni al WAV ni a Whisper. | El WAV ocupa lo mismo. |
| Dejar de capturar | Nada que grabar. | Habría que corregir todos los minutos que siguen. |

Se hace en el momento en que llega cada trocito de audio, para que la pausa corte ya aunque Whisper esté atrasado.

## 4. Quién escribe qué

`marcas` la escribe la app; `pausas`, el motor, que es quien corta el audio y sabe el momento exacto.

## 5. Si la clase se corta o queda en silencio

Decidido por Nacho el 2026-12-21. Las clases suelen tener un recreo de 10 minutos, así que la espera es de **15 minutos**.

- **La app se cierra:** la clase queda en pausa y sigue sola cuando la app vuelve. A los 15 minutos se da por terminada, y dura hasta el momento en que se cerró la app.
- **La app queda abierta pero muda:** es lo más común, porque Zoom queda en la bandeja y Chrome sigue en segundo plano al cerrar sus ventanas. A los 12 minutos sin sonido, la botonera y la ventana avisan "Termino la clase en 3:00" con un botón "La clase sigue". A los 15, la clase termina sola.
- Una pausa hecha a propósito no cuenta como silencio.

| Opción | A favor | En contra |
|---|---|---|
| **Avisar y terminar a los 15 minutos** (elegida) | El recreo no corta la clase, y si te olvidás, igual se cierra y se resume. | Si de verdad no suena nada por 15 minutos, hay que reaccionar al aviso. |
| Preguntar y esperar la respuesta | Nunca corta de más. | Si no estás, la clase queda abierta horas. |
| Terminar a los 10 minutos | Más simple. | El recreo de 10 la cortaría. |

Al retomar después de un cierre, el corte queda como silencio para que los minutos no se corran.

## 6. Si la ventana de Focus se recarga en plena clase

Al recargarse, la ventana le pregunta al motor si hay una clase en curso y la retoma: el reloj, la pausa, el texto en vivo y la botonera. Pasó en una prueba en modo desarrollo; sin esto, la clase seguía grabando sin forma de terminarla.

## Pendiente

- Que el resumen tenga en cuenta lo marcado.

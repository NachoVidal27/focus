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

## Pendiente

- Decidir qué pasa si Zoom se cierra: H6 pide pausar y retomar; la historia de terminar, cerrar la clase sola.
- Que el resumen tenga en cuenta lo marcado.

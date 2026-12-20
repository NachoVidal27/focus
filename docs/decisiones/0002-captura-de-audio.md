# 0002 · Captura del audio de la clase

- **Estado:** decidido el 2026-12-20 para el prototipo.
- **Fecha:** 2026-12-20
- **Decide:** Nacho

## Contexto

Focus tiene que escuchar la clase sin depender de la plataforma. El alcance del MVP pide elegir de qué app se captura: Zoom por defecto, pero también Discord, YouTube o Chrome.

Windows tiene un modo de su sistema de audio (WASAPI) llamado **loopback**. En lugar de grabar el micrófono, graba lo que sale hacia los parlantes. Ese modo se puede usar de dos maneras.

## Pregunta 1: ¿qué se graba?

| Opción | A favor | En contra |
|---|---|---|
| **A. Dispositivo completo** (todo lo que suena en la PC) | Simple y muy probado (PyAudioWPatch). Funciona en cualquier Windows 10/11. | También graba notificaciones, música y los sonidos del propio Focus, que terminan en la transcripción. No sirve para el selector de app del MVP. |
| **B. Por proceso** (solo la app elegida y sus procesos hijos) | Graba solo la clase. Con Chrome entran todas las pestañas, porque el audio sale de un proceso hijo del navegador ("Chrome se captura entero"). Tu micrófono no se graba. | Requiere Windows 10 versión 2004 o posterior. Las librerías de Python que lo hacen son nuevas. Si la app no suena, llega silencio en vez de un error, así que hay que avisar. |

**Decisión:** B, captura por proceso.

## Pregunta 2: ¿dónde corre la captura?

Focus va a tener dos programas: la app (Tauri, en Rust + React) y un proceso aparte en Python que transcribe.

| Opción | A favor | En contra |
|---|---|---|
| **1. En el proceso de Python** | El audio pasa directo de la captura a Whisper. Es rápido de armar y se prueba solo, sin la app. | Depende de una librería de terceros nueva (ProcTap). Si Python se cae, se corta la grabación. La app no "ve" el audio. |
| **2. En Rust, dentro de Tauri** | Usa la API de Windows sin intermediarios. La app puede seguir guardando el audio aunque la transcripción falle, y mostrar el nivel de sonido en la botonera. | Más código, y de bajo nivel. Hace falta un canal para pasar el audio entre los dos programas. |

**Decisión:** 1 para el prototipo.

**Plan:** la captura se va a pasar a Rust (opción 2) más adelante, cuando se arme la app de Tauri. Por eso el prototipo separa la captura del resto: cambiarla de lugar no debería tocar la transcripción.

## Cómo quedó el prototipo (`en_vivo.py`)

El audio pasa por cuatro piezas, una clase cada una:

1. **Captura:** [ProcTap](https://pypi.org/project/proc-tap/) 1.1.1 activa el loopback por proceso con la opción "incluir el árbol de procesos". Entrega audio a 48 kHz, estéreo. Se captura el proceso raíz de la app: si Chrome tiene 30 procesos `chrome.exe`, se elige el primero, y así entran todos sus hijos.
2. **Conversor:** pasa a 16 kHz mono, que es lo que espera Whisper. Usa un filtro pasabajos para que los agudos no se conviertan en ruido.
3. **Cortador:** cada medio segundo corre Silero VAD sobre el audio pendiente. Arma tramos de voz cortados en silencios, de menos de 28 segundos (decisión 0001). Manda un tramo cuando termina una frase con una pausa, o cuando ya hay unos 6 segundos de voz.
4. **Transcriptor:** Whisper small con OpenVINO en la Iris Xe. Acepta un glosario opcional (`--glosario archivo.txt`) que se le pasa a Whisper como texto previo, para que reconozca mejor siglas y nombres de la materia.

Detalles:
- Si la app no manda audio, se rellena con silencio para que los minutos del texto coincidan con el reloj de la clase. Después de 15 segundos sin sonido aparece un aviso.
- El audio se guarda en `datos/en_vivo/` como WAV, para la segunda pasada con el modelo grande. Según la arquitectura, en la app se va a borrar a las 24 horas.
- La lista de apps (`en_vivo.py apps`) usa [pycaw](https://pypi.org/project/pycaw/), que lee las sesiones de audio de Windows, las mismas que muestra el Mezclador de volumen. Por ahora solo ve el dispositivo de salida predeterminado.

## Primera prueba (2026-12-20)

Se reprodujeron 2 minutos de la clase grabada desde un programa aparte y se capturó solo ese programa:
- **Demora del texto:** 2,2 segundos en promedio y 3,3 como máximo, desde que termina la frase hasta que aparece en pantalla.
- **CPU:** 2% en promedio. Whisper corre en la Iris Xe.
- **RAM:** 1.115 MB.
- **Calidad:** la esperada del modelo chico. Entiende bien el hilo de la clase y algunas palabras salen mal, como "Camino Más Córtula". No se midió la precisión de este tramo.

**Falta probar:** una llamada real de Zoom, Discord, un video de YouTube y Chrome con varias pestañas (criterio de éxito del MVP).

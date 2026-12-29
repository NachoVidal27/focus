# 0001 · Transcripción local: motor y modelos

- **Estado:** decidido el 2026-12-20.
- **Fecha:** 2026-12-18
- **Decide:** Nacho

## Contexto

Focus transcribe las clases en la PC del alumno, en dos pasadas: un modelo chico en vivo y uno grande al terminar la clase. La meta es al menos 95% de palabras correctas.

La PC de prueba es una HP ProBook 450 G8 con i5-1135G7 (4 núcleos, 8 hilos), 16 GB de RAM e Intel Iris Xe. Al revisarla apareció también una **NVIDIA GeForce MX450 con 2 GB**, que el plan original no tenía en cuenta.

## Qué se comparó

Los dos tamaños de Whisper se probaron con dos motores (el programa que ejecuta el modelo):

| Motor | Dónde corre | Modelos (int8, Hugging Face) |
|---|---|---|
| OpenVINO GenAI 2026.5.1 | Iris Xe o procesador | `OpenVINO/whisper-small-int8-ov`, `OpenVINO/whisper-large-v3-turbo-int8-ov` |
| faster-whisper 1.2.1 (CTranslate2 4.9.4) | MX450 (CUDA) o procesador | `Systran/faster-whisper-small`, `mobiuslabsgmbh/faster-whisper-large-v3-turbo` |

int8 significa que los pesos del modelo se guardan con números de 8 bits. Así ocupan menos memoria y corren más rápido, a costa de una pérdida de calidad mínima.

## Cómo se midió

- **Audio:** 6 minutos reales de una clase grabada (minutos 7 a 13), en español, con pausas largas mientras el docente comparte pantalla.
- **Una configuración por vez,** cada una en su propio proceso, para que no compitan por recursos.
- **Velocidad:** "veces tiempo real" es la duración del audio dividida por el tiempo de transcripción. Un 7 equivale a una hora de clase en unos 8,5 minutos. No incluye la carga del modelo, que se mide aparte.
- **CPU:** promedio sobre los 8 hilos del procesador. **RAM:** pico del proceso. **VRAM:** pico de memoria de la MX450.
- **Decodificación codiciosa** (`beam_size=1`): en cada paso se elige la palabra más probable, igual en los dos motores.

## Hallazgo: hay que cortar en los silencios

En la primera pasada, el modelo grande falló alrededor de las pausas:
- OpenVINO **se salteó unos 30 segundos**.
- faster-whisper **repitió la misma frase cinco veces** y perdió otras partes.

Whisper procesa el audio en ventanas de 30 segundos, y los silencios largos lo desorientan. La solución fue detectar primero dónde hay voz, con el detector Silero VAD que trae faster-whisper, y transcribir tramos de menos de 30 segundos cortados en silencios. Con eso los dos problemas desaparecieron y la velocidad prácticamente no cambió.

**Decisión tomada:** Focus siempre corta en silencios (VAD) antes de transcribir.

## Resultados (con VAD)

| Configuración | Veces tiempo real | Carga | CPU | RAM proceso | VRAM MX450 |
|---|---|---|---|---|---|
| Grande, OpenVINO, Iris Xe | 7,7 | 7,0 s | 13% | 1.583 MB | — |
| Grande, faster-whisper, MX450 | 7,3 | 5,8 s | 13% | 1.634 MB | 1.085 MB |
| Grande, OpenVINO, procesador | 4,5 | 1,8 s | 48% | 2.006 MB | — |
| Grande, faster-whisper, procesador | 2,6 | 3,5 s | 49% | 1.515 MB | — |
| Chico, faster-whisper, MX450 | 14,8 | 2,3 s | 12% | 686 MB | 669 MB |
| Chico, OpenVINO, procesador | 13,6 | 1,5 s | 46% | 880 MB | — |
| Chico, OpenVINO, Iris Xe | 13,3 | 6,1 s | 13% | 1.119 MB | — |
| Chico, faster-whisper, procesador | 5,5 | 1,3 s | 49% | 1.019 MB | — |

Lectura:
- **Velocidad:** cualquier opción con placa de video alcanza de sobra. El modelo grande procesa una clase de 2 horas en unos 16 minutos.
- **Procesador sin placa:** funciona, pero usa la mitad del CPU. Durante una clase de Zoom eso puede trabar la llamada.
- **Memoria de la MX450:** el modelo grande usa 1.085 MB de 2.048, así que entra bien.
- **Calidad del modelo chico:** se equivoca bastante más con siglas y nombres, y con OpenVINO en la Iris Xe inventó un "la la la" en una pausa. Alcanza para seguir la clase en vivo, pero no para los resúmenes.

## Precisión

Nacho escuchó el fragmento y corrigió el texto a mano; las correcciones fueron mínimas. La precisión es el porcentaje de palabras correctas (1 − WER) y se calculó con `uv run prueba.py precision`.

| Configuración (con VAD) | Precisión | Palabras cambiadas | Omitidas | Agregadas |
|---|---|---|---|---|
| Grande, OpenVINO, Iris Xe | **99,3%** | 3 | 0 | 2 |
| Grande, OpenVINO, procesador | 99,2% | 4 | 0 | 2 |
| Grande, faster-whisper, MX450 | **98,5%** | 6 | 2 | 3 |
| Grande, faster-whisper, procesador | 98,2% | 9 | 2 | 2 |
| Chico, faster-whisper, procesador | 88,5% | 31 | 26 | 25 |
| Chico, faster-whisper, MX450 | 87,9% | 32 | 37 | 17 |
| Chico, OpenVINO, procesador | 86,2% | 35 | 54 | 9 |
| Chico, OpenVINO, Iris Xe | 85,4% | 37 | 54 | 13 |

Sin VAD, el modelo grande cae a entre 86% y 89%, porque pierde los tramos de las pausas.

**El modelo grande supera la meta del 95% con los dos motores**, aun con ruido de fondo e interrupciones. Nacho dio la prueba por válida.

Para el cálculo se ignoran mayúsculas y puntuación, pero se conservan las tildes. El texto de partida fue el del modelo grande con OpenVINO, lo que puede favorecerlo un poco si se escapa algún error.

## Opciones para decidir

1. **OpenVINO en la Iris Xe.** Sirve en casi cualquier notebook con gráficos Intel, que es lo más común entre estudiantes. Comparte memoria y gráficos con Zoom.
2. **faster-whisper en la MX450.** Deja libre la Iris Xe para Zoom, pero solo sirve en equipos con NVIDIA. Además suma unos 1,2 GB de librerías de NVIDIA, que son gratuitas pero no de código abierto, así que habría que revisar sus condiciones antes de distribuirlas con la app.
3. **Elegir el motor según el equipo:** NVIDIA si hay, Intel si no, y procesador como último recurso. Es la opción más robusta para testers, pero implica mantener dos motores.

**Pendiente sobre el modelo chico:** con 85% a 88%, sirve para la transcripción en vivo (preguntas y detección de fechas), pero no para los resúmenes. Esos siempre usan el modelo grande post-clase.

## Decisión

Se usa **OpenVINO** como motor, con las dos pasadas del plan original:

- **En vivo** (preguntas y seguimiento de los temas de la clase): **Whisper small** en la Iris Xe. Es rápido (13 veces tiempo real) y usa poco CPU (13%), así que no compite con Zoom.
- **Post-clase** (resúmenes): **Whisper large-v3-turbo** en la Iris Xe, el más preciso (99,3%).
- **Siempre** se corta el audio en los silencios (VAD) antes de transcribir.

**Por qué OpenVINO y no faster-whisper:** la precisión es equivalente, pero OpenVINO funciona en cualquier notebook con gráficos Intel y no necesita las librerías de NVIDIA, que no son de código abierto. La MX450 queda como posible mejora a futuro.

**Actualización (2026-12-27):** las librerías de NVIDIA se sacaron de `pyproject.toml`, porque la app no las usa y cada instalación bajaba 2 GB de más. Para repetir la prueba en la MX450, los pasos están en `medir`, en `prueba.py`.

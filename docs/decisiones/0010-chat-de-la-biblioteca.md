# 0010 · Chat de la biblioteca

Decidido por Nacho el 2026-12-22. Cubre la historia H21: el botón "Preguntar", que responde solo con lo que se dijo en clase y muestra de qué clase y minuto salió. La H20 (buscar en todas las clases) y la H22 (material docente) quedan para después y van a usar esta misma búsqueda.

## 1. En qué busca

| Opción | A favor | En contra |
|---|---|---|
| **Toda la materia, con la opción "Solo esta clase"** (elegida) | No hace falta acordarse en qué clase se vio. | Puede mezclar clases que dicen cosas distintas: Claude tiene la orden de contar las dos. |
| Solo la clase abierta | Más simple. | No sirve para estudiar para un parcial. |

## 2. Cómo busca

| Opción | A favor | En contra |
|---|---|---|
| **Por significado y por palabras** (elegida) | Encuentra un tema aunque se pregunte con otras palabras. | Un modelo más: unos 135 MB de descarga y cerca de 1 GB de memoria mientras se usa. |
| Solo por palabras | Nada que bajar. | Si el docente dijo "holgura" y se pregunta por "margen", no aparece. |

## 3. Durante una clase

El chat **no se puede usar mientras se graba** (elegida, frente a dejarlo siempre disponible): la memoria y el procesador quedan para Zoom y la transcripción. Vuelve cuando la clase termina. Si había una conversación abierta, se cierra.

## 4. Qué se guarda

Variante propuesta por Nacho: **un resumen de lo aprendido en la conversación, no la conversación completa**.

- Una conversación se cierra con "Nueva", a los 30 minutos sin preguntas o al empezar una clase.
- Al cerrarse, Haiku anota de 1 a 5 ideas, cada una con su clase y minuto. Quedan en "Lo aprendido".
- Los mensajes están en la base solo hasta ese momento. Si el resumen falla (sin internet o con el tope alcanzado), se conservan y se reintenta cada 10 minutos: borrarlos antes sería perder lo aprendido.

## 5. Cómo está hecho

```
transcripción final ─▶ fragmentos de ~1 minuto ─▶ huellas ─▶ SQLite
pregunta ─▶ por significado + por palabras ─▶ 8 mejores ─▶ Haiku ─▶ respuesta con citas
```

- **RAG:** a Claude no se le manda la materia entera, solo los fragmentos que hablan de lo que se preguntó y el índice de clases y temas. Es más barato y más preciso.
- **Huella (embedding):** 384 números que representan de qué habla un texto. Dos textos sobre lo mismo dan números parecidos. Se guardan en el mismo SQLite y se comparan con numpy: con las clases de una materia no hace falta una extensión.
- **Combinar (RRF):** cada búsqueda ordena sus resultados y se suman los puestos. Estar arriba en las dos vale más que ser primero en una.
- **Citas:** cada frase viaja en un bloque propio y la API de Claude devuelve qué bloques usó. Por eso el botón lleva al minuto exacto y Claude no puede inventarlo.
- **Repreguntas:** ve los últimos 6 mensajes, y se busca también junto con la pregunta anterior, para que "¿y un ejemplo?" funcione.
- **Costo:** Haiku, con el mismo freno mensual que el resto. Por precio de lista, una pregunta debería costar menos de una décima de centavo de dólar. Falta confirmarlo con uso real.
- **Clases de antes:** se preparan solas cuando la app está abierta y no se graba.

## 6. En la pantalla

Pedido por Nacho el 2026-12-23, después de usarlo:

- **Agrandar:** un botón lleva el panel a todo el alto de la ventana, en el mismo lugar y un poco más ancho. La biblioteca se angosta para que no quede nada tapado; si la ventana mide menos de 1240 px no hay lugar y el panel queda encima. Focus recuerda el tamaño elegido.
- **Temas citados:** en la lista de temas se iluminan los que cita la última respuesta, con el minuto. Al pasar el mouse por una cita, de esa respuesta o de una anterior, se ilumina solo su tema y la lista se desplaza hasta él.
- El tema iluminado es el que se estaba dando en ese minuto. Si era un aviso o una charla, que no están en la lista, el más cercano.
- En la lista de clases se iluminan las clases citadas.

## 7. Qué modelo de búsqueda

Se compararon tres con 25 preguntas escritas con otras palabras, sobre los 87 fragmentos de una transcripción en vivo de una entrevista de YouTube. "Entre 3" y "entre 8" cuentan en cuántas preguntas el fragmento correcto quedó entre los primeros, combinando con la búsqueda por palabras.

| Modelo | Modelo sin contar el vocabulario | Primero | Entre 3 | Entre 8 | Fragmentos por segundo | Memoria al usarlo |
|---|---|---|---|---|---|---|
| Solo palabras | nada | 5 | 12 | 18 | | |
| **E5-small** (elegido) | 118 MB | 11 | 20 | 23 | 8 | ~1 GB |
| Bekko a8m | 130 MB | 9 | 16 | 23 | 153 | ~0,6 GB |
| Bekko a25m | 199 MB | 10 | 16 | 22 | 41 | ~0,7 GB |

- Lo claro es que buscar por significado ayuda: pasa de 18 a 22 o 23 de 25.
- **Entre los tres hay casi un empate.** Con 25 preguntas, una diferencia de 2 o 3 puede ser azar. Se eligió E5 porque fue el que mejor ordenó y el que menos pesa.
- Su contra es la velocidad: preparar esa entrevista llevó unos 10 segundos en la máquina de prueba. Se hace una sola vez por clase. Si en la PC molesta, Bekko a8m es el reemplazo natural.
- Los tiempos y la memoria son de una computadora en la nube, no de la PC de Nacho.
- La versión del modelo queda fija: las huellas de otra versión no serían comparables.

## Límites conocidos

- La entrevista no es una clase. Hay que repetir la medición con preguntas sobre clases reales.
- Si el modelo no se pudo bajar, busca solo por palabras y reintenta cada 10 minutos.
- Solo usa la transcripción final, no la que sale en vivo.
- Al liberar el modelo no vuelve toda la memoria: en la prueba quedaron unos 350 MB ocupados hasta cerrar la app.

## Cambió después

- Desde la decisión 0011 el chat también busca en el material que se carga en la materia.

## Pendiente

- Probar con la clave de Claude y clases reales: las respuestas se probaron con un Claude simulado.

# 0011 · Glosario y material por materia

Decidido por Nacho el 2026-12-23. Cubre el glosario del alcance inicial y la historia H22 (material docente). El material se separa en **evaluaciones anteriores** y **material académico** (diapositivas, resúmenes, bibliografía).

## 1. Dónde se cargan

| Opción | A favor | En contra |
|---|---|---|
| **En la biblioteca, dentro de la materia: pestañas Clases, Material y Glosario** (elegida) | Todo lo de una materia está en un solo lugar. | La pantalla de la materia tiene una fila más. |
| En Configuración, junto a los horarios | No toca la biblioteca. | El material se consulta seguido y Configuración no es un lugar para eso. |

## 2. Cómo se arma el glosario

| Opción | A favor | En contra |
|---|---|---|
| **A mano, más sugerencias de Haiku a partir del material** (elegida) | Se arma en un minuto y el usuario decide cada término. | Cada archivo académico gasta algo en Claude, con el freno mensual de siempre. |
| Solo a mano | Gratis. | Hay que acordarse de todas las siglas. |

- Las sugerencias salen solo del material académico. Lo que se descarta o se saca no se vuelve a sugerir.
- Vale desde la próxima clase: las ya transcriptas no cambian.
- **Entran unos 40 términos (420 letras).** Whisper recibe el glosario como si fuera lo último que se dijo, y de ese texto mira 224 tokens. Un token son entre 1,6 letras (siglas) y 3 (palabras comunes). Si no entra, Focus avisa y no agrega.

## 3. Para qué se usa el material

| Tipo | Chat | Preguntas | Glosario | Resúmenes |
|---|---|---|---|---|
| Material académico | sí | no | sugiere términos | todavía no |
| Evaluaciones anteriores | sí | dan el estilo y la dificultad | no | no |

- El chat aclara si algo se dijo en clase o está en un archivo, y la cita lleva la página o la diapositiva.
- Descartado por ahora: usar las preguntas reales de una evaluación en el simulacro.
- Con "Solo esta clase" el chat no usa el material.

## 4. Cómo se leen los archivos

| Opción | A favor | En contra |
|---|---|---|
| **En la PC; las páginas escaneadas, con Claude y solo si se pide** (elegida) | Gratis en casi todos los casos y el costo se ve antes de aceptar. | Una página escaneada queda sin leer hasta que se pide. |
| Todo con Claude | Lee también fotos y gráficos. | Se paga siempre, aunque el texto ya esté en el archivo. |

- PDF (pypdfium2), PowerPoint .pptx y Word .docx. Los dos últimos son archivos zip con XML y se leen sin otra librería.
- Leer 20 páginas escaneadas debería costar unos 2 centavos de dólar. Es una estimación por precio de lista.

## 5. Cómo está hecho

```
archivo ─▶ copia en "material" ─▶ texto por página ─▶ fragmentos y huellas ─▶ SQLite ─▶ chat y preguntas
                                                   └▶ Haiku ─▶ términos sugeridos ─▶ glosario ─▶ Whisper
```

- **Copia propia:** Focus guarda cada archivo en la carpeta `material`, al lado de la base. Mover o borrar el original no rompe nada, y quitarlo de Focus borra solo la copia.
- **Qué sale de la PC:** el archivo queda en la PC. A Claude van los fragmentos que hacen falta para una pregunta, las páginas que se piden leer y, para sugerir términos, el comienzo del texto (hasta 40.000 letras) de cada archivo académico.
- **Quién escribe qué** (regla de la 0003): el motor escribe `materiales`, `material_fragmentos` y `terminos_sugeridos`; la app, `glosario`.
- **Búsqueda:** la misma del chat (0010), hecha aparte para el material: hasta 4 fragmentos de cada tipo, además de los 8 de las clases. Así un apunte largo no tapa lo que dijo el docente.

## Límites conocidos

- Claude solo lee páginas escaneadas de PDF. Una diapositiva que es una imagen hay que guardarla como PDF.
- Word no dice en qué página está cada texto, así que esas citas llevan solo el nombre del archivo.
- Al tocar una cita se abre el archivo con el programa de siempre, pero no se puede asegurar que abra en esa página.

## Pendiente

- Medir la transcripción con y sin glosario en la PC de Nacho, con el modelo chico y el grande.
- Probar con la clave de Claude y material real: las respuestas se probaron con un Claude simulado.
- Cuando se haga el backup, incluir la carpeta `material`.
- Usar el material académico en los resúmenes.

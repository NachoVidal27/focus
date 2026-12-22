# 0007 · Idioma de cada clase

Decidido por Nacho el 2026-12-22, después de una prueba con un video en inglés.

## El problema

Whisper recibía siempre "español" (decisión 0001: decirle el idioma lo hace más preciso que dejarlo adivinar). Con audio en inglés, intenta escribir en español lo que oye: traduce mal y, cuando se pierde, repite la misma frase una y otra vez. Pasaba en las dos pasadas, en vivo y final, así que el resumen también salía mal.

## Opciones

| Opción | A favor | En contra |
|---|---|---|
| **Idioma por materia** (elegida) | Whisper nunca adivina; se configura una vez. | Hay que acordarse de elegirlo en una materia nueva que no sea en español. |
| Que Whisper lo detecte solo | Nada que configurar. | El modelo chico se equivoca con frases cortas y con clases en español llenas de términos en inglés. |
| Detectarlo en los primeros 30 segundos | Automático y fijo para toda la clase. | Si la clase arranca con silencio o charla en otro idioma, queda mal entera. |

## Cómo quedó

- Cada materia tiene un idioma (español por defecto, o inglés) en Ajustes → Materias y horarios.
- Al iniciar con "Otra materia o clase extra", se elige el idioma junto al nombre.
- La clase guarda el idioma con que se inició (`clases.idioma`, migración 0005): la transcripción final y los reintentos usan ese, aunque después se cambie el de la materia.
- Filtro contra repeticiones: si una frase es idéntica a las dos anteriores, se descarta. Whisper también puede trabarse así en español, con música o ruido.
- Los resúmenes siguen saliendo en español, aunque la clase sea en inglés.

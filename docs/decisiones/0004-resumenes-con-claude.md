# 0004 · Resúmenes con Claude

- **Estado:** decidido el 2026-12-21. Primera prueba real hecha ese día (express); falta probar Batch y una clase larga.
- **Fecha:** 2026-12-21
- **Decide:** Nacho

## 1. Quién le habla a Claude: el motor de Python

| Opción | A favor | En contra |
|---|---|---|
| **El motor de Python** (elegida) | Ya tiene la transcripción y hay librería oficial de Anthropic. También va a armar las preguntas y el chat. | El motor suma una responsabilidad más. |
| La app, en Rust | Python queda solo para el audio. | La transcripción tendría que viajar de un programa al otro. |

Corre en un hilo aparte: esperar a Claude no frena la captura de audio.

## 2. Cómo se arma: por temas

| Opción | A favor | En contra |
|---|---|---|
| **Por temas** (elegida) | Resumen ordenado, cada punto apunta a su minuto y Sonnet lee solo lo que necesita. | Son dos pasos. |
| Todo de una vez | Más simple. | En clases largas tiende a cuidar menos el final, y cuesta ubicar cada punto. |
| Con búsqueda por significado (embeddings) | Hará falta para el chat y el material docente. | No agrega nada para resumir una sola clase. |

1. **Haiku 5.5** lee la clase y dice en qué línea empieza cada tema, y si es materia de estudio o charla.
2. **Sonnet 5.5** resume cada tema de estudio leyendo solo su tramo, sin agregar nada que no se haya dicho.

Los dos responden JSON con una forma fija. Citan números de línea y el minuto lo pone el motor.

## 3. Batch o express

- **Batch** (lo normal): mitad de precio. Sale solo al terminar la transcripción final, si hay una clave cargada. Suele tardar menos de una hora, con un máximo de 24. Se puede cerrar la app: el pedido queda anotado y se busca al volver a abrirla.
- **Express**: en el momento, a precio completo. Si había un lote en camino, lo cancela; lo que ese lote haya alcanzado a hacer se cobra igual y se anota.
- **Haiku va siempre directo.** Pasarlo por Batch ahorraría una fracción de centavo y obligaría a esperar dos lotes seguidos.

Si algo falla, "Reintentar" pide solo los temas que faltan.

## 4. Clave y gasto

- La clave se guarda en el Administrador de credenciales de Windows. Nunca va a SQLite ni a los registros.
- Cada llamada anota sus tokens y su costo en la tabla `gastos`. Los precios están en `motor/claude.py`: si Anthropic los cambia, hay que actualizarlos ahí.
- Antes de cada pedido se suma lo gastado en el mes, lo reservado por lotes en camino y una estimación alta de lo nuevo. Si pasa el tope (5 USD si no se elige otro), no se envía. Desde el 80% la app muestra un aviso.
- La cuenta es de Focus: no ve lo que se gaste con la misma clave en otros programas. Como segunda barrera conviene poner también un límite en platform.claude.com.

Primera medición: un audio de 3 minutos y medio, en express, costó 3,9 centavos de dólar (7 temas). Para una clase de 2 horas se estiman unos 10 centavos por Batch y 20 express; falta confirmarlo.

## Dos cuidados

- **Saltos de línea en las migraciones.** La app guarda una huella de cada migración y no arranca si el archivo cambia. Git en Windows convierte los saltos de línea, y eso cambia la huella: `.gitattributes` lo evita.
- **Una migración ya aplicada no se edita.** Cualquier cambio de tablas va en un archivo nuevo.

## Pruebas

`uv run python -m unittest discover tests` prueba el proceso y el freno de gasto con un Claude simulado, sin internet ni costo.

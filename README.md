# Focus

Copiloto de cursada para estudiantes: captura y transcribe las clases en la PC, arma resúmenes por materia y recuerda las entregas.

Por ahora el repo tiene la **prueba de transcripción local** ([`prueba.py`](prueba.py)) y el **prototipo de transcripción en vivo** ([`en_vivo.py`](en_vivo.py)), que captura el audio de una sola app (Zoom por defecto). Las decisiones del proyecto quedan registradas en [`docs/decisiones`](docs/decisiones).

**¿Vas a probar Focus en tu PC?** Seguí [`SETUP.md`](SETUP.md).

## Cómo correr la prueba (Windows)

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.11. `uv sync` crea un entorno aislado en `.venv` con las librerías fijadas en `uv.lock`.

```powershell
uv sync
uv run prueba.py recortar CLASE.mp4 --inicio 7:00 --duracion 360
uv run prueba.py medir --vad
uv run prueba.py precision
```

Los modelos van en `models/` (ver la decisión 0001 para saber cuáles y de dónde). El audio, los textos y los resultados quedan en `datos/`, que nunca se sube al repo.

## Cómo correr la transcripción en vivo (Windows 10 2004 o posterior)

```powershell
uv run en_vivo.py apps
uv run en_vivo.py transcribir
uv run en_vivo.py transcribir --app chrome
```

`apps` muestra qué programas tienen audio abierto. `transcribir` captura solo esa app (Zoom si no se indica otra) y muestra el texto a medida que se habla. Se termina con Ctrl+C. El audio y el texto quedan en `datos/en_vivo/`. Ver la decisión 0002.

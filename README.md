# Focus

Copiloto de cursada para estudiantes: captura y transcribe las clases en la PC, arma resúmenes por materia y recuerda las entregas.

Por ahora el repo tiene solo la **prueba de transcripción local** ([`prueba.py`](prueba.py)). Las decisiones del proyecto quedan registradas en [`docs/decisiones`](docs/decisiones).

## Cómo correr la prueba (Windows)

Requisitos: [uv](https://docs.astral.sh/uv/) y Python 3.11. `uv sync` crea un entorno aislado en `.venv` con las librerías fijadas en `uv.lock`.

```powershell
uv sync
uv run prueba.py recortar CLASE.mp4 --inicio 7:00 --duracion 360
uv run prueba.py medir --vad
uv run prueba.py precision
```

Los modelos van en `models/` (ver la decisión 0001 para saber cuáles y de dónde). El audio, los textos y los resultados quedan en `datos/`, que nunca se sube al repo.

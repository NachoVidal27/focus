"""Transcripción en vivo del audio de una app desde la consola, sin la app. Todo corre en esta PC.

  uv run en_vivo.py apps                      -> lista las apps que tienen audio abierto
  uv run en_vivo.py transcribir               -> captura Zoom y muestra el texto en vivo
  uv run en_vivo.py transcribir --app chrome  -> captura otra app (Chrome entero, Discord, etc.)

Ctrl+C termina. El audio (WAV) y el texto quedan en datos/en_vivo/.
Las piezas de audio están en motor/audio.py: este script y la app usan las mismas.
"""
import argparse
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np

from motor.audio import Escucha, Transcriptor, apps_con_audio, buscar_app

RAIZ = Path(__file__).parent
SALIDA = RAIZ / "datos" / "en_vivo"
MODELOS = RAIZ / "models"


def mostrar_apps(apps):
    if not apps:
        print("Ninguna app tiene audio abierto ahora.")
    for i, (pid, (nombre, sonando)) in enumerate(apps.items(), 1):
        print(f"  {i}. {nombre:28} pid {pid:<7} {'sonando' if sonando else 'en silencio'}")


def elegir_app(nombre):
    """Busca la app pedida; si no está abierta, ofrece elegir entre las que tienen audio."""
    encontrada = buscar_app(nombre)
    if encontrada:
        return encontrada
    print(f"No encontré {nombre} abierto. Estas apps tienen audio:")
    apps = apps_con_audio()
    mostrar_apps(apps)
    if not apps:
        raise SystemExit("Abrí la app (o poné algo a sonar) y probá de nuevo.")
    opcion = input("Número de la app a capturar (Enter para salir): ").strip()
    if not opcion.isdigit() or not 1 <= int(opcion) <= len(apps):
        raise SystemExit("Cancelado.")
    pid = list(apps)[int(opcion) - 1]
    return pid, apps[pid][0]


def minuto(segundos):
    return f"{int(segundos // 3600):d}:{int(segundos // 60 % 60):02d}:{int(segundos % 60):02d}"


def transcribir(a):
    import psutil

    if a.pid:
        pid, nombre = a.pid, psutil.Process(a.pid).name()
    else:
        pid, nombre = elegir_app(a.app)
    print(f"Cargando Whisper {a.modelo}...", flush=True)
    glosario = [t.strip() for t in re.split(r"[,\n]", a.glosario.read_text(encoding="utf-8")) if t.strip()] if a.glosario else []
    transcriptor = Transcriptor(MODELOS / f"openvino-{a.modelo}-int8", a.dispositivo, glosario)
    print(f"Modelo listo en {transcriptor.carga_s:.1f} s ({transcriptor.dispositivo}).")

    SALIDA.mkdir(parents=True, exist_ok=True)
    base = SALIDA / f"{datetime.now():%Y-%m-%d_%H%M}_{nombre.removesuffix('.exe')}"
    texto = open(base.with_suffix(".txt"), "w", encoding="utf-8")
    escucha = Escucha(pid, base.with_suffix(".wav"))
    proceso = psutil.Process()
    cpu0 = sum(proceso.cpu_times()[:2])
    latencias, avisado = [], False

    def procesar(tramos):
        for inicio, fin, audio in tramos:
            for s, frase in transcriptor.transcribir(audio):
                linea = f"[{minuto(inicio + s)}] {frase}"
                print(linea, flush=True)
                texto.write(linea + "\n")
            texto.flush()
            # demora entre que se dijo el final del tramo y que aparece el texto
            latencias.append(time.monotonic() - (escucha.t0 + fin))

    escucha.iniciar()
    print(f"Capturando {nombre} (pid {pid}). Ctrl+C para terminar.\n", flush=True)
    try:
        while not a.segundos or time.monotonic() - escucha.t0 < a.segundos:
            procesar(escucha.paso())
            if escucha.callada and not avisado:
                print(f"(aviso: hace 15 s que {nombre} no suena. ¿Está en la llamada y con el volumen subido?)")
            avisado = escucha.callada
            time.sleep(0.05)
    except KeyboardInterrupt:
        print("\nTerminando: transcribo lo que quedaba...", flush=True)
    finally:
        duracion = time.monotonic() - escucha.t0
        procesar(escucha.terminar())
        texto.close()

    cpu = (sum(proceso.cpu_times()[:2]) - cpu0) / duracion / os.cpu_count() * 100
    print(f"\nDuración {minuto(duracion)} | CPU promedio {cpu:.0f}% | RAM {proceso.memory_info().rss // 2**20} MB")
    if latencias:
        print(f"Demora del texto: promedio {np.mean(latencias):.1f} s, máxima {max(latencias):.1f} s "
              f"({len(latencias)} tramos)")
    print(f"Guardado: {base.with_suffix('.wav')} y {base.with_suffix('.txt')}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("apps", help="lista las apps con audio abierto")
    t = sub.add_parser("transcribir", help="captura una app y transcribe en vivo")
    t.add_argument("--app", default="Zoom.exe", help="nombre del programa (Zoom.exe, chrome, Discord...)")
    t.add_argument("--pid", type=int, help="capturar un proceso puntual por su número (para pruebas)")
    t.add_argument("--segundos", type=float, help="terminar solo después de este tiempo")
    t.add_argument("--modelo", default="small", choices=["small", "large-v3-turbo"])
    t.add_argument("--dispositivo", help="GPU.0 = gráficos Intel, CPU = procesador (por defecto, Intel si hay)")
    t.add_argument("--glosario", type=Path, help="archivo de texto con términos de la materia, separados por comas o renglones")
    a = p.parse_args()
    if a.cmd == "apps":
        mostrar_apps(apps_con_audio())
    else:
        transcribir(a)


if __name__ == "__main__":
    main()

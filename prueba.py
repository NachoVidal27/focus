"""Prueba local de transcripción. Todo corre en esta PC: el audio no se sube a ningún lado.

  uv run prueba.py recortar CLASE.mp4 --inicio 12:30   -> datos/fragmento.wav (5 min)
  uv run prueba.py medir                               -> transcribe con cada motor y mide
  uv run prueba.py medir --vad --glosario terminos.txt -> igual, con un glosario (un término por línea)
  uv run prueba.py precision                           -> compara con datos/referencia.txt
"""
import argparse
import json
import os
import re
import subprocess
import sys
import sysconfig
import threading
import time
import unicodedata
import wave
from pathlib import Path

RAIZ = Path(__file__).parent
DATOS = RAIZ / "datos"
MODELOS = RAIZ / "models"
HZ = 16000  # Whisper siempre trabaja con audio mono a 16.000 muestras por segundo

# nombre: (motor, carpeta del modelo, dispositivo, tipo de número)
CONFIGS = {
    "openvino-small-iris": ("openvino", "openvino-small-int8", "GPU.0", None),
    "openvino-small-cpu": ("openvino", "openvino-small-int8", "CPU", None),
    "openvino-turbo-iris": ("openvino", "openvino-large-v3-turbo-int8", "GPU.0", None),
    "openvino-turbo-cpu": ("openvino", "openvino-large-v3-turbo-int8", "CPU", None),
    "faster-small-mx450": ("faster", "faster-whisper-small", "cuda", "int8"),
    "faster-small-cpu": ("faster", "faster-whisper-small", "cpu", "int8"),
    "faster-turbo-mx450": ("faster", "faster-whisper-large-v3-turbo", "cuda", "int8"),
    "faster-turbo-cpu": ("faster", "faster-whisper-large-v3-turbo", "cpu", "int8"),
}


def a_segundos(texto):
    total = 0.0
    for parte in texto.split(":"):
        total = total * 60 + float(parte)
    return total


def recortar(origen, inicio, duracion, destino):
    """Extrae un tramo del audio y lo guarda como WAV mono a 16 kHz."""
    import av

    destino.parent.mkdir(parents=True, exist_ok=True)
    faltan = int(duracion * HZ)
    with av.open(str(origen)) as entrada, wave.open(str(destino), "wb") as salida:
        salida.setnchannels(1)
        salida.setsampwidth(2)
        salida.setframerate(HZ)
        pista = entrada.streams.audio[0]
        entrada.seek(int(inicio * av.time_base))
        conversor = av.AudioResampler(format="s16", layout="mono", rate=HZ)
        for cuadro in entrada.decode(pista):
            if cuadro.time is not None and cuadro.time + cuadro.samples / cuadro.sample_rate <= inicio:
                continue
            for parte in conversor.resample(cuadro):
                datos = parte.to_ndarray().reshape(-1)[:faltan]
                salida.writeframes(datos.tobytes())
                faltan -= len(datos)
            if faltan <= 0:
                break
    print(f"Listo: {destino} ({duracion - faltan / HZ:.0f} s)")


def leer_wav(ruta):
    import numpy as np

    with wave.open(str(ruta), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (HZ, 1, 2):
            raise SystemExit("El WAV tiene que ser mono, 16 bits, 16 kHz. Usá el comando 'recortar'.")
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768


class Medidor:
    """Toma muestras de RAM (y de memoria de la MX450) cada medio segundo."""

    def __init__(self, nvidia):
        import psutil

        self.ps = psutil
        self.proc = psutil.Process()
        self.nvidia = nvidia
        self.ram_proceso = 0
        self.ram_libre_min = psutil.virtual_memory().available
        self.ram_libre_inicio = self.ram_libre_min
        self.vram = 0
        self.fin = threading.Event()
        self.hilo = threading.Thread(target=self._bucle, daemon=True)
        self.hilo.start()

    def _bucle(self):
        while not self.fin.is_set():
            self.ram_proceso = max(self.ram_proceso, self.proc.memory_info().rss)
            self.ram_libre_min = min(self.ram_libre_min, self.ps.virtual_memory().available)
            if self.nvidia:
                r = subprocess.run(
                    ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True)
                if r.returncode == 0:
                    self.vram = max(self.vram, int(r.stdout.split()[0]))
            self.fin.wait(0.5)

    def cpu(self):
        t = self.proc.cpu_times()
        return t.user + t.system

    def cerrar(self):
        self.fin.set()
        self.hilo.join()


def cortar_en_silencios(audio, maximo_s=28):
    """Divide el audio en tramos de habla de menos de 30 s (la ventana de Whisper), cortando en silencios.

    Sin esto, Whisper puede repetir frases o saltearse partes cuando hay pausas largas.
    """
    from faster_whisper.vad import VadOptions, get_speech_timestamps

    opciones = VadOptions(max_speech_duration_s=maximo_s, min_silence_duration_ms=500, speech_pad_ms=200)
    tramos = []
    for h in get_speech_timestamps(audio, opciones):
        if tramos and h["end"] - tramos[-1][0] <= maximo_s * HZ:
            tramos[-1][1] = h["end"]
        else:
            tramos.append([h["start"], h["end"]])
    return [(inicio / HZ, audio[inicio:fin]) for inicio, fin in tramos]


def transcribir_openvino(carpeta, dispositivo, _tipo, glosario=None):
    import openvino_genai

    extra = {}
    if glosario:  # el mismo texto que arma la app
        from motor.audio import texto_glosario
        terminos = [t.strip() for t in glosario.read_text(encoding="utf-8-sig").splitlines() if t.strip()]
        extra["initial_prompt"] = texto_glosario(terminos)

    t = time.perf_counter()
    modelo = openvino_genai.WhisperPipeline(str(carpeta), dispositivo)
    carga = time.perf_counter() - t

    def correr(audio, _vad):
        r = modelo.generate(audio, language="<|es|>", task="transcribe", return_timestamps=True, **extra)
        return [(c.start_ts, c.text.strip()) for c in r.chunks]

    return carga, correr


def transcribir_faster(carpeta, dispositivo, tipo, glosario=None):
    if glosario:
        sys.exit("El glosario se mide solo con los modelos de OpenVINO, que son los que usa la app")
    if dispositivo == "cuda":  # Windows tiene que saber dónde están las librerías de NVIDIA
        for d in (Path(sysconfig.get_paths()["purelib"]) / "nvidia").glob("*/bin"):
            os.add_dll_directory(str(d))
            os.environ["PATH"] = f"{d}{os.pathsep}{os.environ['PATH']}"
    from faster_whisper import WhisperModel

    t = time.perf_counter()
    modelo = WhisperModel(str(carpeta), device=dispositivo, compute_type=tipo, local_files_only=True)
    carga = time.perf_counter() - t

    def correr(audio, vad):
        segmentos, _ = modelo.transcribe(
            audio, language="es", beam_size=1, condition_on_previous_text=not vad)
        return [(s.start, s.text.strip()) for s in segmentos]

    return carga, correr


def medir_una(nombre, ruta_audio, salida, vad, glosario=None):
    """Corre una sola configuración. Cada una va en su propio proceso para no mezclar memoria."""
    motor, carpeta, dispositivo, tipo = CONFIGS[nombre]
    audio = leer_wav(ruta_audio)
    duracion = len(audio) / HZ
    medidor = Medidor(nvidia=dispositivo == "cuda")
    preparar = transcribir_openvino if motor == "openvino" else transcribir_faster
    carga, correr = preparar(MODELOS / carpeta, dispositivo, tipo, glosario)

    cpu0, t0 = medidor.cpu(), time.perf_counter()
    tramos = cortar_en_silencios(audio) if vad else [(0, audio)]
    segmentos = [(inicio + s, t) for inicio, tramo in tramos for s, t in correr(tramo, vad)]
    segundos = time.perf_counter() - t0
    cpu = (medidor.cpu() - cpu0) / segundos / os.cpu_count() * 100
    medidor.cerrar()

    nombre += ("+vad" if vad else "") + ("+glosario" if glosario else "")
    salida.mkdir(parents=True, exist_ok=True)
    (salida / f"{nombre}.txt").write_text("\n".join(t for _, t in segmentos), encoding="utf-8")
    (salida / f"{nombre}.minutos.txt").write_text(
        "\n".join(f"[{int(s // 60):02d}:{int(s % 60):02d}] {t}" for s, t in segmentos), encoding="utf-8")
    mb = 1024 * 1024
    resultado = {
        "config": nombre, "audio_s": round(duracion, 1), "carga_s": round(carga, 1),
        "transcripcion_s": round(segundos, 1), "veces_tiempo_real": round(duracion / segundos, 2),
        "cpu_pct": round(cpu), "ram_proceso_mb": medidor.ram_proceso // mb,
        "ram_sistema_consumida_mb": (medidor.ram_libre_inicio - medidor.ram_libre_min) // mb,
        "ram_libre_min_mb": medidor.ram_libre_min // mb, "vram_mx450_mb": medidor.vram or None,
    }
    (salida / f"{nombre}.json").write_text(json.dumps(resultado, indent=2), encoding="utf-8")


def medir(audio, salida, solo, vad, glosario=None):
    """Corre las configuraciones de a una: en paralelo se robarían recursos y falsearían los números."""
    fallos = 0
    # Las de la MX450 van solo si se piden con --solo, y antes hay que instalar las librerías de NVIDIA (2 GB):
    #   uv pip install nvidia-cublas-cu12==12.9.2.10 nvidia-cudnn-cu12==9.29.0.40
    for nombre in solo or [n for n, c in CONFIGS.items() if c[2] != "cuda"]:
        final = nombre + ("+vad" if vad else "") + ("+glosario" if glosario else "")
        print(f"-> {final}", flush=True)
        (salida / f"{final}.json").unlink(missing_ok=True)
        r = subprocess.run(
            [sys.executable, __file__, "_una", nombre, str(audio), str(salida)]
            + (["--vad"] if vad else []) + (["--glosario", str(glosario)] if glosario else []),
            capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            fallos += 1
            print(f"   FALLÓ (código {r.returncode}): {(r.stderr.strip().splitlines() or ['sin detalle'])[-1]}")
            continue
        d = json.loads((salida / f"{final}.json").read_text(encoding="utf-8"))
        print(f"   {d['veces_tiempo_real']}x tiempo real | carga {d['carga_s']} s | CPU {d['cpu_pct']}% | "
              f"RAM proceso {d['ram_proceso_mb']} MB, sistema {d['ram_sistema_consumida_mb']} MB | "
              f"VRAM {d['vram_mx450_mb'] or '-'}", flush=True)
    return fallos


def normalizar(texto):
    """Ignora mayúsculas y puntuación. Conserva tildes: 'calculo' y 'cálculo' son palabras distintas."""
    texto = unicodedata.normalize("NFC", texto).lower()
    return " ".join("".join(c if c.isalnum() else " " for c in texto).split())


def precision(referencia, salida):
    import jiwer

    # La referencia puede conservar las marcas [mm:ss] al inicio de cada línea: no cuentan como palabras
    texto = re.sub(r"^\s*\[\d+:\d+\]", "", referencia.read_text(encoding="utf-8-sig"), flags=re.M)
    correcta = normalizar(texto)
    print(f"{'configuración':26} precisión  cambiadas  omitidas  agregadas")
    for ruta in sorted(salida.glob("*.txt")):
        nombre = ruta.stem
        if not nombre.endswith(".minutos"):
            m = jiwer.process_words(correcta, normalizar(ruta.read_text(encoding="utf-8")))
            print(f"{nombre:26} {100 * (1 - m.wer):8.1f}%  {m.substitutions:9}  {m.deletions:8}  {m.insertions:9}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("recortar")
    r.add_argument("origen", type=Path)
    r.add_argument("--inicio", default="0", help="mm:ss o hh:mm:ss")
    r.add_argument("--duracion", type=float, default=300)
    r.add_argument("--destino", type=Path, default=DATOS / "fragmento.wav")
    m = sub.add_parser("medir")
    m.add_argument("--audio", type=Path, default=DATOS / "fragmento.wav")
    m.add_argument("--salida", type=Path, default=DATOS / "resultados")
    m.add_argument("--vad", action="store_true", help="cortar antes en los silencios")
    m.add_argument("--solo", nargs="+", choices=CONFIGS)
    m.add_argument("--glosario", type=Path, help="archivo con un término por línea")
    c = sub.add_parser("precision")
    c.add_argument("--referencia", type=Path, default=DATOS / "referencia.txt")
    c.add_argument("--salida", type=Path, default=DATOS / "resultados")
    u = sub.add_parser("_una")
    u.add_argument("nombre")
    u.add_argument("audio", type=Path)
    u.add_argument("salida", type=Path)
    u.add_argument("--vad", action="store_true")
    u.add_argument("--glosario", type=Path)
    a = p.parse_args()
    if a.cmd == "recortar":
        recortar(a.origen, a_segundos(a.inicio), a.duracion, a.destino)
    elif a.cmd == "medir":
        sys.exit(1 if medir(a.audio, a.salida, a.solo, a.vad, a.glosario) else 0)
    elif a.cmd == "precision":
        precision(a.referencia, a.salida)
    else:
        medir_una(a.nombre, a.audio, a.salida, a.vad, a.glosario)


if __name__ == "__main__":
    main()

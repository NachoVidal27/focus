# Receta de PyInstaller para el motor. Desde la raíz del repo:
#
#   uv run pyinstaller empaquetado/focus-motor.spec --noconfirm --distpath empaquetado/dist --workpath empaquetado/build
#
# Deja la carpeta empaquetado/dist/focus-motor, con focus-motor.exe adentro. Los modelos no van: se pasan con --modelos.
# Con la variable FOCUS_PROBAR=1 agrega probar.exe (ver probar.py).
import os

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

RAIZ = os.path.dirname(SPECPATH)

# PyInstaller busca las DLL que faltan en el PATH de quien compila. En la PC de Nacho encontraba primero la msvcp140.dll
# vieja que trae Oracle, y el motor se cerraba al cargar onnxruntime. Así se usan solo las de Windows.
SYSTEM32 = os.path.join(os.environ["SystemRoot"], "System32")
os.environ["PATH"] = os.pathsep.join([SYSTEM32, os.environ["SystemRoot"]])

# OpenVINO carga sus plugins por nombre, así que PyInstaller no los ve. Van el del procesador, el de los gráficos
# Intel y los lectores de los dos formatos que usamos (el propio y ONNX). El de NPU pesa 110 MB y Focus no lo usa.
SOBRA = ("npu", "tensorflow", "pytorch", "paddle", "jax", "_debug", "tbbmalloc_proxy")


def sirve(ruta):
    return not any(s in os.path.basename(ruta).lower() for s in SOBRA)


binarios = [b for p in ("openvino", "openvino_genai", "openvino_tokenizers") for b in collect_dynamic_libs(p) if sirve(b[0])]
datos = [
    (os.path.join(RAIZ, "db", "migraciones", "*.sql"), "db/migraciones"),
    (os.path.join(RAIZ, "nube", "publicado.json"), "nube"),  # solo la dirección pública del bot
    *collect_data_files("openvino", includes=["libs/cache.json"]),  # acelera la primera carga en los gráficos Intel
    *collect_data_files("faster_whisper"),  # el modelo del detector de voz
]

a = Analysis(
    [os.path.join(SPECPATH, "focus_motor.py")],
    pathex=[RAIZ],
    binaries=binarios,
    datas=datos,
    hiddenimports=[
        "openvino_tokenizers",  # los pide openvino_genai desde C++
        *collect_submodules("openvino", filter=lambda m: not m.startswith(("openvino.tools", "openvino.torch", "openvino.frontend."))),
        "huggingface_hub.file_download",  # huggingface_hub importa sus partes recién al usarlas
    ],
    runtime_hooks=[os.path.join(SPECPATH, "solo_vad.py")],
    excludes=["ctranslate2", "av", "faster_whisper.audio", "faster_whisper.transcribe",  # ver solo_vad.py
              "jiwer", "rapidfuzz", "tkinter", "PIL", "matplotlib", "torch", "tensorflow", "pytest", "setuptools", "IPython"],
)
# Lo que PyInstaller suma por su cuenta al seguir dependencias
a.binaries = [b for b in a.binaries if sirve(b[0])]
# Las de C++ de Microsoft, todas de la misma versión: Python trae unas más viejas
a.binaries = [(n, os.path.join(SYSTEM32, n), t) if n.lower().startswith(("msvcp140", "vcruntime140")) else (n, r, t)
              for n, r, t in a.binaries]
pyz = PYZ(a.pure)


def ejecutable(nombre, scripts):
    # console=True: el motor habla por stdin/stdout. La app lo arranca sin mostrar la consola.
    return EXE(pyz, scripts, [], exclude_binaries=True, name=nombre, console=True, upx=False)


ejecutables = [ejecutable("focus-motor", a.scripts)]
if os.environ.get("FOCUS_PROBAR"):
    arranque = [s for s in a.scripts if s[0] != "focus_motor"]
    ejecutables.append(ejecutable("probar", arranque + [("probar", os.path.join(SPECPATH, "probar.py"), "PYSOURCE")]))

COLLECT(*ejecutables, a.binaries, a.datas, name="focus-motor", upx=False)

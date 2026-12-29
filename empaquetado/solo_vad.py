"""Se corre antes que el motor empaquetado, para no llevar 145 MB que no se usan.

De faster-whisper el motor usa solo el detector de voz (faster_whisper.vad), pero al importar el paquete su
__init__ carga también el transcriptor, que necesita ctranslate2 y av. Acá se registra el paquete sin correr ese
__init__. Desde el repo no cambia nada.
"""
import os
import sys
import types

paquete = types.ModuleType("faster_whisper")
paquete.__path__ = [os.path.join(sys._MEIPASS, "faster_whisper")]
sys.modules["faster_whisper"] = paquete

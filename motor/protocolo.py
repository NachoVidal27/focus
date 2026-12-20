"""Canal entre la app y el motor (decisión 0003): una línea de JSON por mensaje.

- La app manda órdenes por la entrada estándar (stdin):   {"cmd": "iniciar", "clase_id": 3, "app": "Zoom.exe"}
- El motor responde con eventos por la salida estándar (stdout):  {"evento": "texto", "clase_id": 3, ...}
- Los registros (logs) y errores de Python van por stderr, que la app solo muestra en su consola.

Cualquier print() suelto de una librería rompería un mensaje, así que al arrancar reservamos la
salida estándar real solo para eventos y mandamos todo lo demás a stderr.
"""
import json
import os
import sys
import threading
import time

_candado = threading.Lock()  # los eventos salen de varios hilos: que no se mezclen dos líneas
_canal = None


def preparar():
    global _canal
    sys.stderr.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    sys.stdout.flush()
    real = os.dup(1)          # copia de la salida estándar verdadera, solo para eventos
    os.dup2(2, 1)             # desde ahora, lo que se escriba en "stdout" va a stderr
    sys.stdout = sys.stderr
    _canal = os.fdopen(real, "w", encoding="utf-8", newline="\n")


def emitir(evento, **datos):
    # default: los números de numpy (np.bool_, np.float32...) se convierten a los de Python
    linea = json.dumps({"evento": evento, **datos}, ensure_ascii=False,
                       default=lambda o: o.item() if hasattr(o, "item") else str(o))
    with _candado:
        _canal.write(linea + "\n")
        _canal.flush()


def _lineas_de_stdin():
    """Lee stdin de a líneas SIN quedarse bloqueado en la lectura.

    En Windows, mientras un hilo está trabado leyendo un pipe, la captura de audio de ProcTap no
    logra arrancar en otro hilo (lo comprobamos: esperaba hasta que llegaba la siguiente orden).
    Por eso preguntamos primero cuántos bytes hay (PeekNamedPipe) y solo leemos lo que ya llegó.
    Si stdin es una consola (pruebas a mano), no es un pipe y se lee de la forma normal.
    """
    import ctypes
    import msvcrt

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    fd = sys.stdin.fileno()
    manija = msvcrt.get_osfhandle(fd)
    pendiente = b""
    while True:
        hay = ctypes.c_ulong()
        if not kernel32.PeekNamedPipe(manija, None, 0, None, ctypes.byref(hay), None):
            if ctypes.get_last_error() == 109:  # ERROR_BROKEN_PIPE: la app cerró el canal
                break
            yield from sys.stdin  # no es un pipe: consola
            return
        if not hay.value:
            time.sleep(0.05)
            continue
        pendiente += os.read(fd, hay.value)
        *lineas, pendiente = pendiente.split(b"\n")
        for linea in lineas:
            yield linea.decode("utf-8", errors="replace")
    if pendiente:
        yield pendiente.decode("utf-8", errors="replace")


def ordenes():
    """Devuelve las órdenes de la app a medida que llegan. Termina cuando la app cierra el canal."""
    for linea in _lineas_de_stdin():
        linea = linea.strip()
        if not linea:
            continue
        try:
            orden = json.loads(linea)
        except json.JSONDecodeError:
            emitir("error", mensaje=f"Orden ilegible: {linea[:80]}")
            continue
        if isinstance(orden, dict):
            yield orden
        else:
            emitir("error", mensaje="Cada orden tiene que ser un objeto JSON")

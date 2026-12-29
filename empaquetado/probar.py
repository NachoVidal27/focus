"""Corre un script de Python DENTRO del paquete, para revisar qué quedó adentro. No va en la versión del usuario:

    probar.exe revisar.py
"""
import sys

sys.argv = sys.argv[1:]
with open(sys.argv[0], encoding="utf-8") as f:
    exec(compile(f.read(), sys.argv[0], "exec"), {"__name__": "__main__", "__file__": sys.argv[0]})

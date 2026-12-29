"""Punto de entrada del motor empaquetado: hace lo mismo que "python -m motor"."""
import multiprocessing

from motor.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()  # si una librería abre un proceso hijo, que no arranque otro motor
    main()

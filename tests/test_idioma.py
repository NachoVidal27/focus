"""El idioma que se le pasa a Whisper y el filtro de frases repetidas (decisión 0007). Sin modelos reales."""
import unittest
from types import SimpleNamespace as Obj

from motor.audio import Transcriptor


def transcriptor(respuestas, idioma="es"):
    t = object.__new__(Transcriptor)  # sin cargar OpenVINO
    t.glosario, t.idioma, t.ultimas, t.pedidos = None, idioma, [], []
    cola = list(respuestas)

    def generate(audio, **opciones):
        t.pedidos.append(opciones)
        return Obj(chunks=[Obj(start_ts=i, text=x) for i, x in enumerate(cola.pop(0))])
    t.modelo = Obj(generate=generate)
    return t


class Idioma(unittest.TestCase):
    def test_usa_el_idioma_de_la_clase(self):
        t = transcriptor([["Hello"]], idioma="en")
        t.transcribir(None)
        self.assertEqual(t.pedidos[0]["language"], "<|en|>")

    def test_descarta_desde_la_tercera_repeticion_aunque_venga_en_otro_tramo(self):
        t = transcriptor([["Y no me ha dado la pena.", "Y no me ha dado la pena."],
                          [" y no me ha dado la pena", "Y no me ha dado la pena."], ["Otra cosa.", "Y no me ha dado la pena."]])
        textos = [x for _ in range(3) for _, x in t.transcribir(None)]
        self.assertEqual(textos, ["Y no me ha dado la pena.", "Y no me ha dado la pena.", "Otra cosa.", "Y no me ha dado la pena."])


if __name__ == "__main__":
    unittest.main()

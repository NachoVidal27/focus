"""Prueba la descarga de los modelos contra un servidor de mentira en esta PC, que se puede cortar cuando haga falta.

    uv run python -m unittest discover tests
"""
import hashlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch

from motor import __main__ as motor
from motor import modelos, protocolo
from motor.base import Base, crear_base
from motor.busqueda import Huellas
from motor.modelos import BUSQUEDA, CHICO, GRANDE, Descarga, Modelo, NoSePudoBajar, completo
from motor.sesion import Sesion

DATOS = {n: os.urandom(600_000) for n in (CHICO, BUSQUEDA, GRANDE)}
CONFIG = b'{"a": 1}'
MODELOS = {n: Modelo(f"repo/{n}", "rev1", {"config.json": (len(CONFIG), None), "sub/pesos.bin": (len(d), hashlib.sha256(d).hexdigest())})
           for n, d in DATOS.items()}


class HuggingFace(BaseHTTPRequestHandler):
    def do_GET(self):
        s = self.server
        rango = self.headers.get("Range")
        s.pedidos.append((self.path, rango))
        if s.error:
            return self.send_error(s.error)
        nombre = self.path.split("/")[2]
        datos = CONFIG if self.path.endswith("config.json") else s.datos[nombre]
        desde = int(rango[6:-1]) if rango and s.con_rangos else 0
        self.send_response(206 if desde else 200)
        self.send_header("Content-Length", str(len(datos) - desde))
        self.end_headers()
        s.puerta.wait(10)
        hasta = len(datos)
        if s.cortar_a and hasta > s.cortar_a:
            hasta, s.cortar_a = desde + s.cortar_a, None  # corta una sola vez
        self.wfile.write(datos[desde:hasta])

    def log_message(self, *_):
        pass


class ConServidor(unittest.TestCase):
    def setUp(self):
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.carpeta = Path(carpeta.name)
        self.servidor = s = ThreadingHTTPServer(("127.0.0.1", 0), HuggingFace)
        s.pedidos, s.error, s.datos, s.con_rangos, s.cortar_a = [], None, dict(DATOS), True, None
        s.puerta = threading.Event()  # cerrada, el servidor no entrega nada
        s.puerta.set()
        threading.Thread(target=s.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        self.eventos, self.listos = [], []
        for parche in (patch.object(modelos, "MODELOS", MODELOS), patch.object(Descarga, "ESPERA_S", 0),
                       patch.object(modelos, "TOTAL", sum(t for m in MODELOS.values() for t, _ in m.archivos.values())),
                       patch.object(modelos, "emitir", lambda e, **d: self.eventos.append(d)),
                       patch.object(modelos.shutil, "disk_usage", lambda _c: Obj(free=self.libre))):
            parche.start()
            self.addCleanup(parche.stop)
        self.libre = 10**12
        self.descarga = self.nueva()

    def nueva(self):
        return Descarga(self.carpeta, self.listos.append, f"http://127.0.0.1:{self.servidor.server_port}")

    def bajar(self, descarga=None):
        descarga = descarga or self.descarga
        descarga.bajar()
        descarga.hilo.join(20)
        return self.eventos[-1]

    def poner(self, nombre, pesos=None):
        (self.carpeta / nombre / "sub").mkdir(parents=True, exist_ok=True)
        (self.carpeta / nombre / "config.json").write_bytes(CONFIG)
        (self.carpeta / nombre / "sub/pesos.bin").write_bytes(DATOS[nombre] if pesos is None else pesos)


class Bajar(ConServidor):
    def test_baja_todo_en_orden(self):
        self.descarga.informar()
        self.assertEqual((self.eventos[-1]["estado"], self.eventos[-1]["hechos"], self.eventos[-1]["completos"]), ("faltan", 0, []))
        fin = self.bajar()
        self.assertEqual((fin["estado"], fin["hechos"], fin["completos"]), ("listos", fin["total"], [CHICO, BUSQUEDA, GRANDE]))
        self.assertEqual(self.listos, [CHICO, BUSQUEDA, GRANDE])
        self.assertEqual((self.carpeta / GRANDE / "sub/pesos.bin").read_bytes(), DATOS[GRANDE])
        self.assertEqual(list(self.carpeta.rglob("*.parte")), [])
        self.assertIn("/resolve/rev1/", self.servidor.pedidos[0][0])

    def test_un_corte_se_retoma_solo(self):
        self.servidor.cortar_a = 250_000
        self.assertEqual(self.bajar()["estado"], "listos")
        self.assertIn((f"/repo/{CHICO}/resolve/rev1/sub/pesos.bin", "bytes=250000-"), self.servidor.pedidos)

    def test_sigue_donde_quedo_al_volver_a_abrir_focus(self):
        (self.carpeta / CHICO / "sub").mkdir(parents=True)
        (self.carpeta / CHICO / "sub/pesos.bin.parte").write_bytes(DATOS[CHICO][:400_000])
        self.descarga.informar()
        self.assertEqual(self.eventos[-1]["hechos"], 400_000)
        self.bajar()
        self.assertIn((f"/repo/{CHICO}/resolve/rev1/sub/pesos.bin", "bytes=400000-"), self.servidor.pedidos)
        self.assertTrue(completo(self.carpeta, CHICO))

    def test_si_el_servidor_no_retoma_empieza_de_nuevo(self):
        self.servidor.cortar_a, self.servidor.con_rangos = 250_000, False
        self.assertEqual(self.bajar()["estado"], "listos")

    def test_sin_internet_avisa_guarda_lo_bajado_y_se_puede_reintentar(self):
        self.servidor.cortar_a = 250_000
        original = self.servidor.pedidos

        class SeCorta(list):
            def append(lista, pedido):
                super().append(pedido)
                if pedido[1]:  # después del primer corte ya no hay internet
                    raise ConnectionAbortedError()
        self.servidor.pedidos = SeCorta()
        with patch.object(self.servidor, "handle_error", lambda *_: None):
            fin = self.bajar()
        self.assertEqual((fin["estado"], fin["codigo"]), ("error", "sin_internet"))
        self.assertEqual(fin["hechos"], len(CONFIG) + 250_000)
        self.descarga.pedir("estado")  # el error no se pierde al preguntar
        self.assertEqual(self.eventos[-1]["codigo"], "sin_internet")
        self.servidor.pedidos = original
        self.assertEqual(self.bajar()["estado"], "listos")

    def test_error_de_hugging_face(self):
        self.servidor.error = 503
        self.assertEqual(self.bajar()["codigo"], "otro")
        self.assertEqual(len(self.servidor.pedidos), Descarga.INTENTOS)
        self.servidor.pedidos.clear()
        self.servidor.error = 404
        self.assertEqual(self.bajar()["codigo"], "otro")
        self.assertEqual(len(self.servidor.pedidos), 1)  # no tiene sentido insistir

    def test_archivo_danado(self):
        self.servidor.datos[CHICO] = b"x" * len(DATOS[CHICO])
        fin = self.bajar()
        self.assertEqual((fin["codigo"], fin["completos"]), ("otro", []))
        self.assertIn("dañado", fin["mensaje"])
        self.servidor.datos[CHICO] = DATOS[CHICO] + b"de mas"
        self.assertEqual(self.bajar()["codigo"], "otro")
        self.assertEqual([p for p in self.carpeta.rglob("pesos*")], [])

    def test_sin_espacio(self):
        self.libre = 2_900_000_000
        with patch.object(modelos, "TOTAL", 1_200_000_000):
            fin = self.bajar()
        self.assertEqual((fin["codigo"], self.servidor.pedidos), ("sin_espacio", []))
        self.assertIn("3,0 GB", fin["mensaje"])

    def test_con_una_parte_bajada_pide_menos_espacio(self):
        self.poner(GRANDE)
        self.libre = modelos.LUGAR_DE_MAS + 2 * (600_000 + len(CONFIG))  # justo para los dos que faltan
        self.assertEqual(self.bajar()["estado"], "listos")

    def test_se_llena_el_disco_en_el_medio(self):
        class Lleno(io.RawIOBase):
            def write(self, _):
                raise OSError(28, "No space left on device")
        with patch("motor.modelos.open", lambda *a, **k: Lleno(), create=True):
            self.assertEqual(self.bajar()["codigo"], "sin_espacio")
        self.assertEqual(len(self.servidor.pedidos), 1)

    def test_un_archivo_incompleto_no_cuenta(self):
        for nombre in MODELOS:
            self.poner(nombre)
        self.descarga.informar()
        self.assertEqual(self.eventos[-1]["estado"], "listos")
        self.poner(GRANDE, DATOS[GRANDE][:-1])
        self.assertFalse(completo(self.carpeta, GRANDE))
        self.assertEqual(self.bajar()["estado"], "listos")
        self.assertEqual([p for p, _ in self.servidor.pedidos], [f"/repo/{GRANDE}/resolve/rev1/sub/pesos.bin"])

    def test_pedir_dos_veces_no_baja_dos_veces(self):
        self.servidor.puerta.clear()
        self.descarga.bajar()
        hilo = self.descarga.hilo
        self.descarga.bajar()
        self.assertIs(self.descarga.hilo, hilo)
        self.assertEqual(self.eventos[-1]["estado"], "bajando")
        # el chat necesita el suyo: no abre otra descarga, falla y prueba más tarde
        with self.assertRaises(NoSePudoBajar):
            Huellas(self.carpeta, self.descarga).de_preguntas(["hola"])
        self.servidor.puerta.set()
        hilo.join(20)
        self.assertEqual(len(self.servidor.pedidos), 6)

    def test_el_chat_baja_el_suyo_si_nadie_mas_esta_bajando(self):
        self.descarga.asegurar(BUSQUEDA)
        self.assertEqual(self.eventos[-1]["completos"], [BUSQUEDA])
        self.servidor.pedidos.clear()
        self.descarga.asegurar(BUSQUEDA)
        self.assertEqual(self.servidor.pedidos, [])

    def test_avisa_a_lo_sumo_dos_veces_por_segundo(self):
        with patch.object(modelos, "TROZO", 1000):
            self.bajar()
        self.assertLess(len(self.eventos), 10)


class ClaseSinModeloGrande(ConServidor):
    """El motor entero, con un Whisper de mentira y las órdenes una por una."""

    def setUp(self):
        super().setUp()
        self.ruta = self.carpeta / "p.db"
        crear_base(self.ruta)
        self.base = Base(self.ruta)
        self.addCleanup(self.base.con.close)
        self.base._guardar("INSERT INTO clases (id, app, inicio) VALUES (1, 'Zoom.exe', '')")
        self.wav = self.carpeta / "audio" / "clase-1.wav"
        self.wav.parent.mkdir()
        self.wav.write_bytes(b"audio")

    def estado(self):
        return self.base._filas("SELECT estado FROM transcripciones WHERE clase_id = 1")[0]["estado"]

    def correr(self, ordenes):
        """ordenes: un generador que manda órdenes y mira lo que va pasando."""
        self.salida = []
        emitir = lambda e, **d: self.salida.append((e, d))  # noqa: E731

        def post_clase(sesion):
            sesion.base.estado(sesion.clase_id, "lista")
            emitir("estado", clase_id=sesion.clase_id, estado="lista")
        quieto = lambda self: None  # noqa: E731
        descarga = lambda carpeta, al_completar: Descarga(carpeta, al_completar, f"http://127.0.0.1:{self.servidor.server_port}")  # noqa: E731
        with patch.object(motor, "emitir", emitir), patch("motor.sesion.emitir", emitir), \
             patch.object(motor, "Base", lambda _ruta: self.base), \
             patch.object(protocolo, "preparar"), patch.object(protocolo, "ordenes", ordenes), \
             patch.object(modelos, "Descarga", descarga), patch.object(Sesion, "_post_clase", post_clase), \
             patch.object(motor.Telegram, "start", quieto), patch.object(motor.Resumidor, "start", quieto), \
             patch.object(motor.Preguntador, "start", quieto), patch.object(motor.Lector, "start", quieto), \
             patch.object(motor.Chat, "start", quieto), patch("logging.basicConfig"), \
             patch("sys.argv", ["motor", "--base", str(self.ruta), "--modelos", str(self.carpeta)]):
            motor.main()

    def esperar(self, condicion):
        fin = time.monotonic() + 8
        while not condicion() and time.monotonic() < fin:
            time.sleep(0.02)
        self.assertTrue(condicion())

    def test_sin_el_modelo_chico_no_empieza(self):
        def ordenes():
            yield {"cmd": "iniciar", "clase_id": 1, "app": "Zoom.exe"}
        self.correr(ordenes)
        [(evento, datos)] = [x for x in self.salida if x[0] != "listo"]
        self.assertEqual((evento, datos["clase_id"]), ("error", 1))
        self.assertIn("falta bajar", datos["mensaje"])
        self.assertEqual(self.base._filas("SELECT * FROM transcripciones"), [])

    def test_la_clase_espera_y_se_procesa_sola_al_bajarlo(self):
        self.poner(CHICO)
        self.base._guardar("INSERT INTO clases (id, app, inicio) VALUES (2, 'Zoom.exe', '')")

        def en_vivo(sesion):
            sesion.base.estado(sesion.clase_id, "procesando", audio=str(self.wav))

        def ordenes():
            for i in (1, 2):
                yield {"cmd": "iniciar", "clase_id": i, "pid": os.getpid()}
                self.esperar(lambda: ("esperando_modelo", {"clase_id": i}) in self.salida)
            self.assertEqual(self.estado(), "procesando")
            yield {"cmd": "modelos", "accion": "bajar"}
            # ninguna orden más: las dos se procesan solas, de a una
            self.esperar(lambda: [d["clase_id"] for e, d in self.salida if e == "estado" and d["estado"] == "lista"] == [1, 2])
        with patch.object(Sesion, "_en_vivo", en_vivo):
            self.correr(ordenes)
        self.assertEqual(self.estado(), "lista")

    def test_al_abrir_sin_el_modelo_la_clase_sigue_pendiente_y_no_se_borra_su_audio(self):
        self.base.estado(1, "procesando", audio=str(self.wav))
        viejo = self.wav.with_name("clase-9.wav")
        viejo.write_bytes(b"audio")
        hace_dos_dias = time.time() - 48 * 3600
        for wav in (self.wav, viejo):
            os.utime(wav, (hace_dos_dias, hace_dos_dias))

        def ordenes():
            time.sleep(1.2)
            yield {"cmd": "modelos", "accion": "estado"}
        self.correr(ordenes)
        self.assertEqual(self.salida, [("listo", {"version": 1, "pendientes": [1]})])
        self.assertEqual((self.estado(), self.wav.exists(), viejo.exists()), ("procesando", True, False))
        # ya transcripta, se borra como siempre
        self.base.estado(1, "lista")
        motor.borrar_audios_viejos(self.wav.parent, self.base.audios_sin_transcribir())
        self.assertFalse(self.wav.exists())


class Lista(unittest.TestCase):
    def test_las_revisiones_son_las_de_la_guia(self):
        guia = (Path(__file__).parent.parent / "SETUP.md").read_text(encoding="utf-8")
        for nombre in (CHICO, GRANDE):
            m = modelos.MODELOS[nombre]
            self.assertIn(f"{m.repo} --revision {m.revision} --local-dir models/{nombre}", guia)
        self.assertEqual(json.dumps(list(modelos.MODELOS)), json.dumps([CHICO, BUSQUEDA, GRANDE]))


if __name__ == "__main__":
    unittest.main()

"""Arranque del motor:  uv run python -m motor --base RUTA/focus.db

La app lo arranca así y le habla por stdin/stdout (ver protocolo.py). Órdenes que entiende:

  {"cmd": "apps"}                                      -> {"evento": "apps", "apps": [{pid, nombre, sonando}]}
  {"cmd": "iniciar", "clase_id": 3, "app": "Zoom.exe"} -> eventos "estado", "texto", "aviso", "progreso"
     (en lugar de "app" puede ir "pid". El glosario de la materia lo lee de la base)
     (evento "app" {clase_id, abierta, segundo}: la app se cerró o volvió en plena clase)
  {"cmd": "sesion"}                                    -> evento "sesion": la clase en curso, si hay
     {clase_id, estado, app, segundo, pausa_s, cerrada_s, callada, preguntas}, o {clase_id: null}
     (evento "fin_por_silencio" {clase_id, termina_en_s}: la clase termina sola en esos segundos si nada
      suena; termina_en_s null = ya no)
  {"cmd": "seguir"}                                    -> la clase sigue: el silencio vuelve a contar desde cero
  {"cmd": "terminar"}                                  -> corta la captura y arranca la pasada post-clase
  {"cmd": "pausar"} / {"cmd": "reanudar"}              -> evento "pausa" {clase_id, activa, segundo}
  {"cmd": "resumir", "clase_id": 3, "express": false}  -> eventos "resumen" {clase_id, estado}
  {"cmd": "preguntas", "clase_id": 3, "mas": false}    -> evento "cuestionario" {clase_id, estado}
     (crea las preguntas de los temas que no tienen; con "mas", otra tanda para todos)
  {"cmd": "preguntas_vivo", "activas": true, "cada_min": 15}  -> evento "preguntas_vivo" {clase_id, activas, mensaje}
     (y durante la clase, evento "preguntas" {clase_id, cantidad} cada vez que hay nuevas)
  {"cmd": "chat", "materia": "Redes", "pregunta": "...", "clase_id": 3}  -> eventos "chat" {materia, estado, ...}
     (clase_id opcional: busca solo en esa. estado: preparando | buscando | escribiendo {trozo} | listo {texto, citas} |
      error {mensaje}. Con una clase en curso responde error: el chat vuelve al terminar)
  {"cmd": "chat_nueva", "materia": "Redes"}            -> cierra la conversación y guarda lo aprendido: evento
     "aprendido" {materia, estado: resumiendo | listo | pendiente, mensaje}
  {"cmd": "material", "accion": "agregar", "materia": "Redes", "tipo": "evaluacion", "rutas": ["C:/..."]}
     -> eventos "material" {materia, id, hechas, total}: algo cambió, hay que volver a leer la lista (hechas y total
        solo mientras lee). tipo: evaluacion | academico
     (con "id": accion quitar, abrir (con el programa de Windows) o leer (Claude lee las páginas escaneadas))
  {"cmd": "clave"}                                     -> evento "clave" {estado: guardada | falta}
     (con "valor": la comprueba, la guarda en Windows y responde guardada | rechazada)
  {"cmd": "modelos", "accion": "estado"}               -> evento "modelos" {estado, hechos, total, completos, codigo, mensaje}
     estado: faltan, bajando, listos o error. hechos y total, en bytes. completos: las carpetas que ya están.
     Con error, codigo es sin_internet, sin_espacio u otro. Con "accion": "bajar", baja lo que falte (unas dos
     veces por segundo dice cómo va). Una clase terminada sin el modelo grande avisa "esperando_modelo" {clase_id}
     y se procesa sola cuando está
  {"cmd": "telegram", "accion": "estado"}              -> evento "telegram" {estado, mensaje, bot, codigo}
     (accion: estado | conectar | desconectar | sincronizar; estado: sin_conectar | esperando | conectado | no_disponible)
     (evento "respuestas_telegram" {respuestas: [{pregunta_id, elegida, acierto, fecha}]}: las guarda la app, que
      después pide "sincronizar" para que la nube las borre)
  {"cmd": "pc"}                                        -> evento "pc" {windows, graficos (null: usa el procesador), libre, necesita}
  {"cmd": "probar_audio", "app": "chrome.exe"}         -> eventos "prueba" {app, estado, texto} (ver instalacion.py). No guarda nada
  {"cmd": "consola"}                                   -> abre en el navegador la página de Claude donde se crean las claves
  {"cmd": "salir"}

Para probarlo a mano sin la app:  uv run python -m motor --base datos/prueba.db --crear-base
y escribir las órdenes en la consola, una por línea.
"""
import argparse
import logging
import threading
import time
from pathlib import Path

from . import instalacion, modelos, protocolo
from .audio import apps_con_audio, buscar_app
from .base import Base, crear_base
from .busqueda import Huellas
from .chat import Chat
from .material import Lector
from .preguntas import Preguntador
from .protocolo import emitir
from .resumen import Resumidor
from .sesion import Sesion
from .telegram import Telegram

VERSION = 1
RAIZ = Path(__file__).parent.parent
log = logging.getLogger("motor")


def borrar_audios_viejos(carpeta, sin_transcribir=(), horas=24):
    """El audio de las clases se guarda solo 24 horas (decisión de arquitectura), salvo que falte transcribirlo."""
    conservar = {ruta.name for ruta in sin_transcribir}
    limite = time.time() - horas * 3600
    for wav in carpeta.glob("*.wav"):
        if wav.stat().st_mtime < limite and wav.name not in conservar:
            wav.unlink(missing_ok=True)
            log.info("Borrado audio viejo: %s", wav.name)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--base", type=Path, required=True, help="archivo SQLite de Focus")
    p.add_argument("--audio", type=Path, help="carpeta para los WAV (por defecto, 'audio' junto a la base)")
    p.add_argument("--modelos", type=Path, default=RAIZ / "models")
    p.add_argument("--dispositivo", help="GPU.0 = gráficos Intel, CPU = procesador (por defecto, Intel si hay)")
    p.add_argument("--crear-base", action="store_true", help="solo desarrollo: crear las tablas sin la app")
    a = p.parse_args()

    protocolo.preparar()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s motor %(levelname)s %(message)s")
    if a.crear_base:
        crear_base(a.base)
    carpeta_audio = a.audio or a.base.parent / "audio"
    carpeta_audio.mkdir(parents=True, exist_ok=True)
    base = Base(a.base)
    borrar_audios_viejos(carpeta_audio, base.audios_sin_transcribir())
    telegram = Telegram(base)
    telegram.start()
    preguntador = Preguntador(base, al_cambiar=lambda: telegram.pedir("sincronizar"))
    preguntador.start()
    resumidor = Resumidor(base, al_tener_temas=preguntador.pedir)
    resumidor.start()

    lector = Lector(base, a.base.parent / "material")
    lector.start()

    def nueva_sesion(clase_id, **extra):
        return Sesion(base, clase_id, carpeta_audio / f"clase-{clase_id}.wav", a.modelos, a.dispositivo,
                      al_terminar=resumidor.clase_lista, **extra)

    def al_completar(modelo):
        if modelo == modelos.GRANDE:
            retomar()
        elif modelo == modelos.BUSQUEDA:
            chat.modelo_no_antes = 0  # si estaba esperando para reintentar, ya puede

    sesion = prueba = None
    descarga = modelos.Descarga(a.modelos, al_completar)
    chat = Chat(base, Huellas(a.modelos, descarga), grabando=lambda: sesion is not None and sesion.grabando)
    chat.start()

    cola = []  # clases que quedaron sin su transcripción final: se cerró la app procesando, o faltaba el modelo grande
    turno = threading.RLock()  # la sesión la cambian las órdenes y el hilo que atiende la cola

    def retomar():
        with turno:
            cola.extend(c for c, _ in base.pendientes() if c not in cola)

    def siguiente():
        nonlocal sesion
        with turno:
            if not cola or (sesion is not None and sesion.is_alive()) or not modelos.completo(a.modelos, modelos.GRANDE):
                return
            clase_id = cola.pop(0)
            if clase_id in dict(base.pendientes()):  # mientras esperaba, pudo terminarse sola o borrarse
                sesion = nueva_sesion(clase_id)
                sesion.start()

    def atender_cola():
        while True:
            time.sleep(1)
            try:
                siguiente()
            except Exception:
                log.exception("No pude retomar una clase")

    retomar()
    emitir("listo", version=VERSION, pendientes=list(cola))
    siguiente()
    threading.Thread(target=atender_cola, daemon=True, name="cola").start()
    for orden in protocolo.ordenes():
        cmd = orden.get("cmd")
        try:
            if cmd == "apps":
                emitir("apps", apps=[{"pid": pid, "nombre": n, "sonando": s}
                                     for pid, (n, s) in apps_con_audio().items()])
            elif cmd == "iniciar":
                with turno:
                    clase_id = orden.get("clase_id")
                    if sesion is not None and sesion.is_alive():
                        emitir("error", clase_id=clase_id,
                               mensaje="Todavía estoy procesando otra clase. Esperá a que termine.")
                    elif not isinstance(clase_id, int) or not base.existe_clase(clase_id):
                        emitir("error", mensaje=f"No existe la clase {clase_id}: la app tiene que crearla antes.")
                    elif not modelos.completo(a.modelos, modelos.CHICO):
                        emitir("error", clase_id=clase_id, mensaje="Todavía falta bajar el modelo que transcribe la clase. "
                                                                   "Terminá la instalación y volvé a iniciarla.")
                    else:
                        if orden.get("pid"):
                            import psutil
                            pid, app = orden["pid"], psutil.Process(orden["pid"]).name()
                        else:
                            encontrada = buscar_app(orden.get("app") or "Zoom.exe")
                            pid, app = encontrada if encontrada else (None, None)
                        if pid is None:
                            emitir("error", clase_id=clase_id,
                                   mensaje=f"No encontré {orden.get('app') or 'Zoom'} abierto.")
                        else:
                            chat.empieza_clase()
                            sesion = nueva_sesion(clase_id, pid=pid, app=app)
                            sesion.start()
            elif cmd == "sesion":
                viva = sesion is not None and sesion.is_alive()
                emitir("sesion", **({**sesion.informe(), "preguntas": preguntador.activas_en(sesion.clase_id)}
                                    if viva else {"clase_id": None}))
            elif cmd == "seguir":
                if sesion is None:
                    raise RuntimeError("No hay ninguna clase grabándose.")
                sesion.seguir()
            elif cmd == "terminar":
                if sesion is not None and sesion.grabando:
                    sesion.parar.set()
                else:
                    emitir("error", mensaje="No hay ninguna clase grabándose.")
            elif cmd in ("pausar", "reanudar"):
                if sesion is None:
                    raise RuntimeError("No hay ninguna clase grabándose.")
                sesion.pausar(cmd == "pausar")
            elif cmd == "resumir":
                if base.existe_clase(orden.get("clase_id")):
                    resumidor.pedir(orden["clase_id"], express=bool(orden.get("express")))
                else:
                    emitir("error", mensaje=f"No existe la clase {orden.get('clase_id')}.")
            elif cmd == "preguntas":
                if base.existe_clase(orden.get("clase_id")):
                    preguntador.pedir(orden["clase_id"], mas=bool(orden.get("mas")))
                else:
                    emitir("error", mensaje=f"No existe la clase {orden.get('clase_id')}.")
            elif cmd == "preguntas_vivo":
                if not orden.get("activas"):
                    preguntador.desactivar()
                elif sesion is None or not sesion.grabando:
                    raise RuntimeError("No hay ninguna clase grabándose.")
                else:
                    preguntador.activar(sesion, orden.get("cada_min") or 15)
            elif cmd == "chat":
                chat.preguntar(orden["materia"], orden["pregunta"], orden.get("clase_id"))
            elif cmd == "chat_nueva":
                chat.nueva(orden["materia"])
            elif cmd == "material":
                lector.pedir(orden)
            elif cmd == "clave":
                if valor := (orden.get("valor") or "").strip():
                    resumidor.cargar_clave(valor)
                else:
                    resumidor.informar_clave()
            elif cmd == "modelos":
                descarga.pedir(orden.get("accion"))
            elif cmd == "pc":
                threading.Thread(target=instalacion.revisar_pc, args=(descarga,), daemon=True, name="pc").start()
            elif cmd == "probar_audio":
                if sesion is not None and sesion.is_alive():
                    raise RuntimeError("Hay una clase en curso: probá el audio cuando termine.")
                if prueba is None or not prueba.is_alive():  # apretar dos veces no arranca dos
                    prueba = instalacion.PruebaDeAudio(orden["app"], a.modelos, a.dispositivo)
                    prueba.start()
            elif cmd == "consola":
                instalacion.abrir_consola()
            elif cmd == "telegram":
                telegram.pedir(orden.get("accion"))
            elif cmd == "salir":
                break
            else:
                emitir("error", mensaje=f"Orden desconocida: {cmd}")
        except Exception as e:
            log.exception("Falló la orden %s", cmd)
            emitir("error", mensaje=str(e))

    # La app cerró el canal: si se estaba grabando, se corta. Lo que falte se retoma la próxima vez.
    if sesion is not None and sesion.grabando:
        sesion.parar.set()
        sesion.audio_cerrado.wait(timeout=10)  # que el WAV quede bien cerrado antes de salir
    log.info("Motor terminado")


if __name__ == "__main__":
    main()

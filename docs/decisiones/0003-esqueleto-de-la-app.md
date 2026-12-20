# 0003 · Esqueleto de la app: comunicación, base de datos y empaquetado

- **Estado:** decidido el 2026-12-20.
- **Fecha:** 2026-12-20
- **Decide:** Nacho

## Contexto

Focus tiene dos programas:
- **La app**, hecha con Tauri. La parte nativa está en Rust y la ventana en React.
- **El motor**, en Python. Captura el audio, transcribe y escribe los resultados (decisiones 0001 y 0002).

Antes de escribir código había que decidir tres cosas: cómo se hablan, quién maneja la base de datos y cómo llega Python a la PC de otro usuario.

## 1. Comunicación: Python como "sidecar", con mensajes por stdin/stdout

| Opción | A favor | En contra |
|---|---|---|
| **Sidecar con stdin/stdout** (elegida) | Tauri lo trae de fábrica y se encarga de arrancar y cerrar Python. No abre puertos, así que ningún otro programa puede meterse. Se puede probar escribiendo las órdenes a mano. | Hay un único canal: un `print` suelto rompe un mensaje. Solo la app puede hablar con el motor. |
| Servidor local (HTTP + WebSocket) | Es el patrón de las apps web y se puede probar desde el navegador. | Hay que manejar puertos y un token de seguridad, y suma librerías. |
| Named pipes o gRPC | Robustos. | Demasiada maquinaria para unas pocas frases por segundo. |

**Cómo quedó:** cada mensaje es una línea de JSON.
- La app manda **órdenes** por stdin: `{"cmd": "iniciar", "clase_id": 3, "app": "Zoom.exe"}`.
- El motor responde con **eventos** por stdout: `{"evento": "texto", "clase_id": 3, "inicio_s": 125.4, "texto": "..."}`.
- Los registros (logs) de Python van por stderr.

Para que ningún `print` rompa el canal, al arrancar el motor reserva la salida estándar real solo para eventos y desvía todo lo demás a stderr. La lista completa de órdenes y eventos está en `motor/__main__.py`.

**Hallazgo en la prueba:** en Windows, mientras un hilo está trabado leyendo stdin, la captura de ProcTap no logra arrancar en otro hilo. Se quedaba esperando hasta que llegaba la orden siguiente. Por eso el motor primero pregunta cuántos bytes llegaron (`PeekNamedPipe`) y lee solo lo que ya hay.

## 2. Base de datos: un solo archivo SQLite, y cada programa escribe lo suyo

| Opción | A favor | En contra |
|---|---|---|
| Solo Python | Un único programa toca la base. | Para ver la biblioteca, Python tiene que estar corriendo y libre. |
| Solo la app | La app funciona sin Python. | El chat y la búsqueda necesitarían ir y volver por el canal todo el tiempo. |
| **Los dos, cada uno con su parte** (elegida) | Cada uno hace lo que mejor sabe, y la biblioteca se ve aunque Python esté ocupado. | Hay que respetar qué tabla escribe cada uno. |

**Reglas:**
- La base usa el modo **WAL**: uno escribe y los demás leen al mismo tiempo, sin bloquearse.
- **Cada tabla tiene un único programa que escribe.** Las dos partes leen todo.
  - `clases` la escribe **la app**: lo que carga el usuario al iniciar y al terminar una clase.
  - `transcripciones` (estado de cada clase) y `segmentos` (el texto con su segundo) las escribe **el motor**.
  - Las tablas futuras se crean recién cuando se sabe quién las escribe.
- **Las tablas se definen en un único lugar,** `db/migraciones/`. La app las aplica al arrancar y el motor solo se conecta. En desarrollo, sin la app, el motor las crea con `--crear-base`.
- El motor guarda cada frase en vivo como pasada `vivo`. Al terminar, la pasada post-clase la reemplaza por la pasada `final`, que es la que se usa para los resúmenes.
- Si la app se cierra en medio de una clase, la próxima vez el motor retoma las clases que quedaron sin la pasada final, siempre que el audio siga ahí.
- El audio se borra a las 24 horas.

## 3. Empaquetado: PyInstaller en modo carpeta

| Opción | A favor | En contra |
|---|---|---|
| **PyInstaller, modo carpeta** (elegida) | Es la herramienta más usada. El tester instala y listo. | Instalador de unos 150–200 MB. Algunos antivirus desconfían hasta que la app esté firmada. Cada actualización baja todo de nuevo. |
| Instalador chico con uv | Liviano, y las actualizaciones son fáciles. | El primer uso necesita internet y tarda varios minutos. Si falla, la app queda rota. |
| Nuitka | Más rápido y con menos alertas de antivirus. | Compila lento, choca con librerías nativas y cuesta depurarlo. |

Medido en la PC de Nacho: las librerías del motor pesan unos 450 MB sin las de NVIDIA. Los modelos pesan aparte 1 GB y se bajan en el primer uso.

**Mientras desarrollamos no se empaqueta nada:** la app arranca el motor del repo con `uv run python -m motor`. PyInstaller entra recién cuando se arme el primer instalador para un tester.

## Primera prueba del motor (2026-12-20)

Se reprodujo 1 minuto de la clase grabada desde un programa aparte y se manejó el motor con órdenes JSON, como lo va a hacer la app:
- **Arranque del modelo chico:** 5 segundos. Las frases fueron llegando en vivo como eventos `texto`.
- **Pasada post-clase:** el modelo grande tardó entre 7 y 20 segundos en cargar. Mandó el progreso y guardó la versión final en la base ("submarino Polaris" y "Técnica de Evaluación y Revisión de Proyectos", que el modelo chico había entendido mal).

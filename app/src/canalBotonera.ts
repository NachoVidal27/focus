// La botonera flotante es otra ventana de la app. La principal lleva la cuenta de todo y le manda el
// estado; la botonera solo lo dibuja y avisa qué botón se apretó. Así hay un solo lugar con la verdad.
import { emitTo, listen } from "@tauri-apps/api/event";
import { WebviewWindow } from "@tauri-apps/api/webviewWindow";
import { availableMonitors, PhysicalPosition, primaryMonitor } from "@tauri-apps/api/window";
import type { TipoMarca } from "./base";

export type EstadoBotonera = {
  acento: string;
  desde: number; // hora (en ms) del segundo 0 de la clase
  pausadaDesde: number | null; // hora (en ms) en que empezó la pausa
  sinAudio: boolean;
  terminaA: number | null; // hora (en ms) en que la clase termina sola por silencio, si nadie dice que sigue
  cerrada: { app: string; desde: number } | null; // la app de la clase se cerró, y a qué hora (en ms)
  preguntas: { activas: boolean; cadaMin: number };
  marca: { n: number; tipo: TipoMarca; guardada: boolean } | null; // la última; n cambia con cada una
};
export type AccionBotonera = "lista" | "abrir" | "pausar" | "reanudar" | "seguir" | "terminar" | "preguntas" | TipoMarca;

const ESTADO = "botonera:estado";
const ACCION = "botonera:accion";
const MOVIDA = "botonera:movida";

// Más grande que la píldora, para que entre el cartelito de cada botón. Lo que sobra deja pasar los clics.
const ANCHO = 540;
const ALTO = 112;
const MARGEN = 24; // con los 12 px de abajo de la ventana, queda a 36 px del borde, como en el mockup

export const mandarEstado = (e: EstadoBotonera) => emitTo("botonera", ESTADO, e);
export const mandarAccion = (a: AccionBotonera) => emitTo("main", ACCION, a);
export const mandarPosicion = (x: number, y: number) => emitTo("main", MOVIDA, `${x},${y}`);
export const escucharEstado = (f: (e: EstadoBotonera) => void) => listen<EstadoBotonera>(ESTADO, (e) => f(e.payload));
export const escucharAccion = (f: (a: AccionBotonera) => void) => listen<AccionBotonera>(ACCION, (e) => f(e.payload));
export const escucharPosicion = (f: (p: string) => void) => listen<string>(MOVIDA, (e) => f(e.payload));

/** La posición guardada, si sigue cayendo dentro de una pantalla (pudo desconectarse un monitor). */
async function posicionInicial(guardada: string | null): Promise<PhysicalPosition | null> {
  const [x, y] = (guardada ?? "").split(",").map(Number);
  if (guardada && Number.isFinite(x) && Number.isFinite(y))
    for (const { scaleFactor: f, workArea: { position: p, size: s } } of await availableMonitors())
      if (x >= p.x && y >= p.y && x + ANCHO * f <= p.x + s.width && y + ALTO * f <= p.y + s.height) return new PhysicalPosition(x, y);
  const m = await primaryMonitor();
  if (!m) return null;
  const { position: p, size: s } = m.workArea; // sin la barra de tareas
  const f = m.scaleFactor;
  return new PhysicalPosition(Math.round(p.x + (s.width - ANCHO * f) / 2), Math.round(p.y + s.height - (ALTO + MARGEN) * f));
}

export async function abrirBotonera(guardada: string | null) {
  await cerrarBotonera();
  const ventana = new WebviewWindow("botonera", {
    url: "index.html",
    title: "Focus · botonera",
    width: ANCHO,
    height: ALTO,
    visible: false, // se muestra ya ubicada
    decorations: false,
    transparent: true,
    shadow: false,
    resizable: false,
    maximizable: false,
    minimizable: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    focus: false,
    focusable: false, // apretar un botón no le saca el foco a Zoom
  });
  await new Promise<void>((lista, fallo) => {
    ventana.once("tauri://created", () => lista());
    ventana.once("tauri://error", (e) => fallo(new Error(`No pude abrir la botonera: ${e.payload}`)));
  });
  const donde = await posicionInicial(guardada);
  if (donde) await ventana.setPosition(donde);
  await ventana.show();
}

export async function cerrarBotonera() {
  await (await WebviewWindow.getByLabel("botonera"))?.destroy();
}

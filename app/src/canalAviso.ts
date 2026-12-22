// El aviso "Hay 2 preguntas nuevas", abajo a la derecha. Es otra ventana porque durante la clase la
// principal está minimizada: así se ve sobre Zoom sin taparlo ni sacarle el foco (decisión 0008).
import { emitTo, listen } from "@tauri-apps/api/event";
import { WebviewWindow } from "@tauri-apps/api/webviewWindow";
import { PhysicalPosition, primaryMonitor } from "@tauri-apps/api/window";

export type AccionAviso = "abrir" | "cerrar";
const ACCION = "aviso:accion";
const ANCHO = 364; // 340 del aviso más el lugar para la sombra
const ALTO = 84;
const MARGEN = 12;
const DURA_MS = 20_000; // después se va solo; las preguntas quedan guardadas

export const mandarAccionAviso = (a: AccionAviso) => emitTo("main", ACCION, a);
export const escucharAviso = (f: (a: AccionAviso) => void) => listen<AccionAviso>(ACCION, (e) => f(e.payload));

let seVa: ReturnType<typeof setTimeout>;

export async function abrirAviso(cantidad: number, acento: string) {
  await cerrarAviso();
  const ventana = new WebviewWindow("aviso", {
    url: `index.html?${new URLSearchParams({ cantidad: String(cantidad), acento })}`,
    title: "Focus · aviso",
    width: ANCHO,
    height: ALTO,
    visible: false, // se muestra ya ubicado
    decorations: false,
    transparent: true,
    shadow: false,
    resizable: false,
    maximizable: false,
    minimizable: false,
    skipTaskbar: true,
    alwaysOnTop: true,
    focus: false,
    focusable: false,
  });
  await new Promise<void>((lista, fallo) => {
    ventana.once("tauri://created", () => lista());
    ventana.once("tauri://error", (e) => fallo(new Error(`No pude abrir el aviso: ${e.payload}`)));
  });
  const m = await primaryMonitor();
  if (m) {
    const { position: p, size: s } = m.workArea; // sin la barra de tareas
    const f = m.scaleFactor;
    await ventana.setPosition(new PhysicalPosition(
      Math.round(p.x + s.width - (ANCHO + MARGEN) * f), Math.round(p.y + s.height - (ALTO + MARGEN) * f)));
  }
  await ventana.show();
  seVa = setTimeout(() => cerrarAviso().catch(console.error), DURA_MS);
}

export async function cerrarAviso() {
  clearTimeout(seVa);
  await (await WebviewWindow.getByLabel("aviso"))?.destroy();
}

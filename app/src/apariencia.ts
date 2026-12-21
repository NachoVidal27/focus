// Tema (oscuro, claro o como Windows) y color de acento. Se guardan en la tabla ajustes y se aplican
// como atributos y variables de CSS: los colores de cada tema están todos juntos al principio de App.css.
import { getCurrentWindow } from "@tauri-apps/api/window";
import { guardarAjuste, leerAjustes } from "./base";

export const TEMAS = { oscuro: "Oscuro", claro: "Claro", windows: "Como Windows" } as const;
export const ACENTOS = { azul: "#8FA2FF", morado: "#B79CFF", amarillo: "#FFC857" } as const;

export type Apariencia = { tema: keyof typeof TEMAS; acento: keyof typeof ACENTOS };

const INICIAL: Apariencia = { tema: "oscuro", acento: "amarillo" };
const windowsEnClaro = matchMedia("(prefers-color-scheme: light)");
let actual = INICIAL;

function pintar() {
  const claro = actual.tema === "claro" || (actual.tema === "windows" && windowsEnClaro.matches);
  document.documentElement.dataset.tema = claro ? "claro" : "oscuro";
  document.documentElement.style.setProperty("--acento", ACENTOS[actual.acento]);
}
windowsEnClaro.addEventListener("change", pintar);

function aplicar(a: Apariencia) {
  actual = a;
  pintar();
  // el vidrio (Mica) lo dibuja Windows, así que también hay que decirle a la ventana qué tema usar
  const deVentana = { oscuro: "dark", claro: "light", windows: null } as const;
  getCurrentWindow().setTheme(deVentana[a.tema]).then(pintar).catch(console.error);
}

/** Se llama antes de dibujar la app, para que no aparezca un instante con otros colores. */
export async function cargarApariencia(): Promise<Apariencia> {
  let guardada: Record<string, string> = {};
  try {
    guardada = await leerAjustes();
  } catch (e) {
    console.error(e); // si la base no abre, la app igual arranca y muestra el error
  }
  const a: Apariencia = {
    tema: guardada.tema in TEMAS ? (guardada.tema as Apariencia["tema"]) : INICIAL.tema,
    acento: guardada.acento in ACENTOS ? (guardada.acento as Apariencia["acento"]) : INICIAL.acento,
  };
  aplicar(a);
  return a;
}

export async function cambiarApariencia(a: Apariencia) {
  aplicar(a);
  await guardarAjuste("tema", a.tema);
  await guardarAjuste("acento", a.acento);
}

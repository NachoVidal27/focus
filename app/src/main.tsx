import React from "react";
import ReactDOM from "react-dom/client";
import { getCurrentWindow } from "@tauri-apps/api/window";
import "@fontsource-variable/manrope"; // la fuente de la guía de estilo, incluida en la app (sin internet)

const dibujar = (pantalla: React.ReactNode) =>
  ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(<React.StrictMode>{pantalla}</React.StrictMode>);

// Las tres ventanas abren esta misma página. Cada una carga solo lo suyo, así las flotantes quedan livianas.
const ventana = getCurrentWindow().label;
if (ventana === "botonera") {
  const { default: Botonera } = await import("./Botonera");
  dibujar(<Botonera />);
} else if (ventana === "aviso") {
  const { default: Aviso } = await import("./Aviso");
  dibujar(<Aviso />);
} else {
  const [{ default: App }, { cargarApariencia }] = await Promise.all([import("./App"), import("./apariencia")]);
  dibujar(<App aparienciaInicial={await cargarApariencia()} />);
}

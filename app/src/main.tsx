import React from "react";
import ReactDOM from "react-dom/client";
import "@fontsource-variable/manrope"; // la fuente de la guía de estilo, incluida en la app (sin internet)
import App from "./App";
import "./App.css";

ReactDOM.createRoot(document.getElementById("root") as HTMLElement).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

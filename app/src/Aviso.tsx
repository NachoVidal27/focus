// Lo que se ve en la ventana del aviso. No decide nada: le dice a la principal qué botón se apretó.
import type { CSSProperties } from "react";
import { mandarAccionAviso } from "./canalAviso";
import { plural } from "./formato";
import { IconoCerrar, IconoPregunta } from "./Iconos";
import "./Aviso.css";

export default function Aviso() {
  const datos = new URLSearchParams(location.search);
  return (
    <div className="aviso-flotante" role="status" style={{ "--acento": datos.get("acento") ?? "#ffc857" } as CSSProperties}>
      <IconoPregunta tam={18} />
      <span>Hay {plural(Number(datos.get("cantidad")), "pregunta nueva", "preguntas nuevas")}</span>
      <button className="abrir" onClick={() => mandarAccionAviso("abrir")}>Abrir</button>
      <button className="cerrar" aria-label="Cerrar aviso" onClick={() => mandarAccionAviso("cerrar")}><IconoCerrar /></button>
    </div>
  );
}

// Campos de fecha y hora con formato fijo: DD/MM/AAAA y 24 horas.
// Los de HTML (type="date" y "time") los dibuja Windows con su formato regional, que en muchas PCs pone el mes
// primero y la hora con AM/PM. Estos muestran siempre lo mismo y guardan como siempre: "2026-12-22" y "19:00".
import { useEffect, useState } from "react";

type Props<T> = { valor: T; alCambiar: (v: T) => void; etiqueta?: string; className?: string };

const aTexto = (iso: string) => (iso ? `${iso.slice(8, 10)}/${iso.slice(5, 7)}/${iso.slice(0, 4)}` : "");

/** "22/12/2026" -> "2026-12-22"; null si no es una fecha que exista. */
export function leerFecha(texto: string): string | null {
  const m = /^(\d{1,2})\/(\d{1,2})\/(\d{4})$/.exec(texto.trim());
  if (!m) return null;
  const [d, mes, a] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const f = new Date(a, mes - 1, d);
  if (f.getFullYear() !== a || f.getMonth() !== mes - 1 || f.getDate() !== d) return null; // 31/02 no existe
  return `${a}-${String(mes).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

/** "9:5" o "0905" -> "09:05"; null si no es una hora. */
export function leerHora(texto: string): string | null {
  const m = /^(\d{1,2}):?(\d{2})$/.exec(texto.trim());
  if (!m || Number(m[1]) > 23 || Number(m[2]) > 59) return null;
  return `${m[1].padStart(2, "0")}:${m[2]}`;
}

/** Pone las barras solas mientras se escribe: "22122026" -> "22/12/2026". */
function conBarras(texto: string) {
  const n = texto.replace(/\D/g, "").slice(0, 8);
  return [n.slice(0, 2), n.slice(2, 4), n.slice(4)].filter(Boolean).join("/");
}

/** Mientras se escribe guarda el texto; avisa el cambio recién cuando es una fecha válida. */
export function CampoFecha({ valor, alCambiar, etiqueta, className = "" }: Props<string>) {
  const [texto, setTexto] = useState(aTexto(valor));
  useEffect(() => setTexto(aTexto(valor)), [valor]);
  const mal = texto.length === 10 && !leerFecha(texto);
  return (
    <input className={`campo fecha ${mal ? "invalido" : ""} ${className}`} inputMode="numeric" placeholder="DD/MM/AAAA" aria-label={etiqueta}
      value={texto} aria-invalid={mal}
      onChange={(e) => {
        const borrando = (e.nativeEvent as InputEvent).inputType?.startsWith("delete");
        const t = borrando ? e.target.value : conBarras(e.target.value); // al borrar no se vuelven a poner las barras
        setTexto(t);
        const iso = leerFecha(t);
        if (iso && iso !== valor) alCambiar(iso);
      }}
      onBlur={() => setTexto(aTexto(valor))} />
  );
}

/** La hora vacía vale "" (en los eventos es opcional). */
export function CampoHora({ valor, alCambiar, etiqueta, className = "" }: Props<string>) {
  const [texto, setTexto] = useState(valor);
  useEffect(() => setTexto(valor), [valor]);
  const mal = texto !== "" && texto.length >= 4 && !leerHora(texto);
  return (
    <input className={`campo hora ${mal ? "invalido" : ""} ${className}`} inputMode="numeric" placeholder="HH:MM" aria-label={etiqueta}
      value={texto} aria-invalid={mal}
      onChange={(e) => {
        let t = e.target.value.replace(/[^\d:]/g, "").slice(0, 5);
        if (t.length > texto.length && /^\d{2}$/.test(t)) t += ":"; // "19" -> "19:"
        setTexto(t);
        const h = t === "" ? "" : leerHora(t);
        if (h !== null && h !== valor) alCambiar(h);
      }}
      onBlur={() => setTexto(valor)} />
  );
}

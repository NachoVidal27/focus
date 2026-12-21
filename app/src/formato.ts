export function minuto(segundos: number) {
  const s = Math.floor(segundos);
  const h = Math.floor(s / 3600);
  const mmss = `${String(Math.floor(s / 60) % 60).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
  return h ? `${h}:${mmss}` : mmss;
}

export function fecha(iso: string) {
  return new Date(iso).toLocaleString("es-UY", { weekday: "short", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export const dolares = (n: number) => `US$ ${n.toFixed(2)}`;

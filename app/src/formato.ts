export function minuto(segundos: number) {
  const s = Math.floor(segundos);
  const h = Math.floor(s / 3600);
  const mmss = `${String(Math.floor(s / 60) % 60).padStart(h ? 2 : 1, "0")}:${String(s % 60).padStart(2, "0")}`;
  return h ? `${h}:${mmss}` : mmss;
}

/** 10080 -> "2 h 48 min" */
export function duracion(segundos: number) {
  const min = Math.max(1, Math.round(segundos / 60));
  const h = Math.floor(min / 60);
  return h ? `${h} h${min % 60 ? ` ${min % 60} min` : ""}` : `${min} min`;
}

export const dia = (iso: string) =>
  new Date(iso).toLocaleDateString("es-UY", { weekday: "long", day: "numeric", month: "long" }).replace(",", "");

export const hora = (iso: string) =>
  new Date(iso).toLocaleTimeString("es-UY", { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });

export const mesActual = () => new Date().toLocaleDateString("es-UY", { month: "long" }).toLowerCase();

export const dolares = (n: number) => `US$ ${n.toFixed(2).replace(".", ",")}`;

/** "chrome.exe" -> "Google Chrome" */
export function nombreApp(exe: string) {
  const conocidas: Record<string, string> = {
    "zoom.exe": "Zoom",
    "chrome.exe": "Google Chrome",
    "discord.exe": "Discord",
    "msedge.exe": "Microsoft Edge",
    "firefox.exe": "Firefox",
    "brave.exe": "Brave",
    "opera.exe": "Opera",
    "ms-teams.exe": "Microsoft Teams",
    "whatsapp.root.exe": "WhatsApp",
    "vlc.exe": "VLC",
  };
  return conocidas[exe.toLowerCase()] ?? exe.replace(/\.exe$/i, "");
}

export const plural = (n: number, uno: string, varios: string) => `${n} ${n === 1 ? uno : varios}`;

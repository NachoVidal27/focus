// Iconos lineales de la guía de estilo (estilo Lucide, trazo 1.7). Son los mismos trazos del mockup.
import type { ReactNode } from "react";

function Icono({ children, tam = 18, trazo = 1.7, lleno }: { children: ReactNode; tam?: number; trazo?: number; lleno?: boolean }) {
  return (
    <svg aria-hidden="true" width={tam} height={tam} viewBox="0 0 24 24" fill={lleno ? "currentColor" : "none"} stroke="currentColor"
      strokeWidth={trazo} strokeLinecap="round" strokeLinejoin="round">
      {children}
    </svg>
  );
}

export const IconoBiblioteca = ({ tam }: { tam?: number }) => (
  <Icono tam={tam}><path d="M2 4h6a4 4 0 0 1 4 4v13a3 3 0 0 0-3-3H2z" /><path d="M22 4h-6a4 4 0 0 0-4 4v13a3 3 0 0 1 3-3h7z" /></Icono>
);
export const IconoPanel = () => (
  <Icono><rect x="3" y="3" width="7" height="9" rx="1.5" /><rect x="14" y="3" width="7" height="5" rx="1.5" /><rect x="14" y="12" width="7" height="9" rx="1.5" /><rect x="3" y="16" width="7" height="5" rx="1.5" /></Icono>
);
export const IconoCalendario = () => (
  <Icono><rect x="3" y="4" width="18" height="18" rx="2" /><path d="M16 2v4M8 2v4M3 10h18" /></Icono>
);
export const IconoConfiguracion = () => (
  <Icono><path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6" /></Icono>
);
export const IconoVolver = () => <Icono tam={16} trazo={2}><path d="M15 18l-6-6 6-6" /></Icono>;
export const IconoSeguir = () => <Icono trazo={2}><path d="M9 18l6-6-6-6" /></Icono>;
export const IconoBuscar = () => <Icono tam={16} trazo={2}><circle cx="11" cy="11" r="7" /><path d="M20 20l-3.5-3.5" /></Icono>;
export const IconoListo = () => <Icono trazo={2.2}><path d="M20 6L9 17l-5-5" /></Icono>;
export const IconoMas = () => <Icono tam={14} trazo={2.4}><path d="M12 5v14M5 12h14" /></Icono>;
export const IconoCerrar = () => <Icono tam={14} trazo={2.2}><path d="M18 6L6 18M6 6l12 12" /></Icono>;

// ---------- botonera y marcas ----------
type Marca = { tam?: number; lleno?: boolean };
export const IconoImportante = ({ tam = 20, lleno }: Marca) => (
  <Icono tam={tam} lleno={lleno}><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z" /></Icono>
);
export const IconoRepasar = ({ tam = 20, lleno }: Marca) => (
  <Icono tam={tam} lleno={lleno}><path d="M19 21l-7-5-7 5V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2z" /></Icono>
);
export const IconoPregunta = ({ tam = 20 }: { tam?: number }) => (
  <Icono tam={tam}><circle cx="12" cy="12" r="10" /><path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3M12 17h.01" /></Icono>
);
export const IconoPausa = () => (
  <Icono tam={20}><rect x="6" y="4" width="4" height="16" rx="1" /><rect x="14" y="4" width="4" height="16" rx="1" /></Icono>
);
export const IconoReanudar = () => <Icono tam={20}><path d="M7 4l13 8-13 8z" /></Icono>;
export const IconoTerminar = () => <Icono tam={20}><rect x="5" y="5" width="14" height="14" rx="2.5" /></Icono>;
export const IconoAbrir = () => <Icono><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7" /></Icono>;

// ---------- chat ----------
export const IconoChat = () => <Icono tam={20} trazo={2}><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" /></Icono>;
export const IconoAgrandar = () => <Icono tam={16} trazo={2}><path d="M7 8l5-5 5 5M7 16l5 5 5-5" /></Icono>;
export const IconoAchicar = () => <Icono tam={16} trazo={2}><path d="M7 4l5 5 5-5M7 20l5-5 5 5" /></Icono>;
export const IconoEnviar = () => <Icono tam={16} trazo={2.2}><path d="M12 19V5M5 12l7-7 7 7" /></Icono>;

// ---------- cuestionario ----------
export const IconoReloj = () => <Icono tam={16} trazo={2}><circle cx="12" cy="13" r="8" /><path d="M12 9v4l2 2M9 2h6" /></Icono>;
export const IconoPulgar = ({ abajo }: { abajo?: boolean }) => (
  <Icono><g transform={abajo ? "rotate(180 12 12)" : undefined}><path d="M7 10v12" /><path d="M15 5.88L14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88z" /></g></Icono>
);

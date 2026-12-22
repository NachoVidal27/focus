// Puente con el motor de Python (decisión 0003). La parte Rust reenvía cada línea JSON que escribe el
// motor como un evento "motor", y manda nuestras órdenes al stdin del motor con el comando motor_enviar.
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

export type AppConAudio = { pid: number; nombre: string; sonando: boolean };

export type RespuestaTelegram = { pregunta_id: number; elegida: number; acierto: boolean; fecha: string };

export type EventoMotor =
  | { evento: "listo"; version: number; pendientes: number[] }
  | { evento: "apps"; apps: AppConAudio[] }
  | { evento: "estado"; clase_id: number; estado: "cargando" | "grabando" | "procesando" | "lista"; app?: string; segmentos?: number }
  | { evento: "texto"; clase_id: number; inicio_s: number; texto: string }
  | { evento: "aviso"; clase_id: number; tipo: "silencio"; activo: boolean }
  | { evento: "pausa"; clase_id: number; activa: boolean; segundo: number }
  | { evento: "app"; clase_id: number; abierta: boolean; segundo: number }
  | { evento: "sesion"; clase_id: null }
  | { evento: "sesion"; clase_id: number; estado: "cargando" | "grabando" | "procesando"; app?: string; segundo?: number;
      pausa_s?: number | null; cerrada_s?: number | null; callada?: boolean;
      termina_en_s?: number | null; preguntas?: boolean }
  | { evento: "fin_por_silencio"; clase_id: number; termina_en_s: number | null }
  | { evento: "progreso"; clase_id: number; porcentaje: number }
  | { evento: "resumen"; clase_id: number; estado: string }
  | { evento: "fechas"; clase_id: number; cantidad: number }
  | { evento: "cuestionario"; clase_id: number; estado: string }
  | { evento: "preguntas"; clase_id: number; cantidad: number }
  | { evento: "preguntas_vivo"; clase_id: number; activas: boolean; mensaje?: string | null }
  | { evento: "telegram"; estado: "sin_conectar" | "esperando" | "conectado" | "no_disponible"; mensaje?: string; bot?: string; codigo?: string }
  | { evento: "respuestas_telegram"; respuestas: RespuestaTelegram[] }
  | { evento: "clave"; estado: "guardada" | "falta" | "rechazada"; mensaje?: string }
  | { evento: "error"; clase_id?: number; mensaje: string }
  | { evento: "motor_cerrado" };

export type OrdenMotor =
  | { cmd: "apps" }
  | { cmd: "iniciar"; clase_id: number; app?: string; pid?: number; glosario?: string }
  | { cmd: "terminar" }
  | { cmd: "sesion" }
  | { cmd: "seguir" }
  | { cmd: "pausar" }
  | { cmd: "reanudar" }
  | { cmd: "resumir"; clase_id: number; express: boolean }
  | { cmd: "preguntas"; clase_id: number; mas: boolean }
  | { cmd: "preguntas_vivo"; activas: boolean; cada_min?: number }
  | { cmd: "telegram"; accion: "estado" | "conectar" | "desconectar" | "sincronizar" }
  | { cmd: "clave"; valor?: string };

export const enviar = (orden: OrdenMotor) => invoke<void>("motor_enviar", { orden });

export const escucharMotor = (alRecibir: (e: EventoMotor) => void) =>
  listen<EventoMotor>("motor", (e) => alRecibir(e.payload));

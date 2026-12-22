// Cuentas del calendario, sin pantallas ni base: qué clases caen cada día según el horario,
// cuál es la próxima y qué recordatorios tocan ahora (decisión 0006). Todo en hora local.
import type { Evento, Horario, Materia, TipoEvento } from "./base";

/** Date -> 'AAAA-MM-DD' en hora local (toISOString usaría la hora de Greenwich y cambiaría el día de noche). */
export function fechaDe(d: Date) {
  const dos = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${dos(d.getMonth() + 1)}-${dos(d.getDate())}`;
}

/** 'AAAA-MM-DD' (y 'HH:MM') -> Date local */
export function aFecha(fecha: string, hora = "00:00") {
  const [a, m, d] = fecha.split("-").map(Number);
  const [h, min] = hora.split(":").map(Number);
  return new Date(a, m - 1, d, h, min);
}

export const sumarDias = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);

/** 1 lunes ... 7 domingo (getDay usa 0 para el domingo) */
export const diaSemana = (d: Date) => ((d.getDay() + 6) % 7) + 1;

/** El lunes de la semana de esa fecha */
export const lunesDe = (d: Date) => sumarDias(d, 1 - diaSemana(d));

/** Días enteros de hoy a esa fecha: 0 hoy, 1 mañana. */
export const diasHasta = (fecha: string, hoy = new Date()) =>
  Math.round((aFecha(fecha).getTime() - aFecha(fechaDe(hoy)).getTime()) / 86_400_000);

export const DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];
export const DIAS_CORTOS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"];
export const TIPOS: Record<TipoEvento, string> = { clase: "Clase", entrega: "Entrega", parcial: "Parcial", otro: "Otro" };

/** Una clase del horario en un día concreto. */
export type Ocurrencia = { horario: Horario; materia: Materia; fecha: string; inicio: Date; fin: Date };

/** Las clases del horario entre dos fechas, incluidas las dos. */
export function clasesEntre(horarios: Horario[], materias: Materia[], desde: Date, hasta: Date): Ocurrencia[] {
  const lista: Ocurrencia[] = [];
  for (let d = desde; d <= hasta; d = sumarDias(d, 1)) {
    const fecha = fechaDe(d);
    for (const h of horarios) {
      const materia = materias.find((m) => m.id === h.materia_id);
      if (!materia || h.dia !== diaSemana(d) || fecha < h.desde || fecha > h.hasta) continue;
      lista.push({ horario: h, materia, fecha, inicio: aFecha(fecha, h.inicio), fin: aFecha(fecha, h.fin) });
    }
  }
  return lista.sort((a, b) => a.inicio.getTime() - b.inicio.getTime());
}

/** La que está en curso o la próxima, mirando hasta dos semanas adelante. */
export function proximaClase(horarios: Horario[], materias: Materia[], ahora = new Date()) {
  return clasesEntre(horarios, materias, sumarDias(ahora, 0), sumarDias(ahora, 14)).find((o) => o.fin > ahora) ?? null;
}

/** "Hoy de 19:00 a 22:00", "Mañana de...", "El jueves de..." */
export function cuandoEs(o: Ocurrencia, ahora = new Date()) {
  const dias = diasHasta(o.fecha, ahora);
  const dia = dias === 0 ? "Hoy" : dias === 1 ? "Mañana" : `El ${DIAS[diaSemana(o.inicio) - 1].toLowerCase()}`;
  return `${dia} de ${o.horario.inicio} a ${o.horario.fin}`;
}

/** Para "Empieza en": horas y minutos que faltan, como 1:26. */
export function faltan(hasta: Date, ahora = new Date()) {
  const min = Math.max(0, Math.ceil((hasta.getTime() - ahora.getTime()) / 60_000));
  return `${Math.floor(min / 60)}:${String(min % 60).padStart(2, "0")}`;
}

// ---------- recordatorios ----------

export const AVISO_DIAS = [3, 1]; // H27: 3 y 1 días antes, salvo que el usuario elija otros
export const AVISO_CLASE_MIN = 10; // el aviso de "tu clase empieza en..."
const HORA_AVISO = 9; // los recordatorios de entregas salen desde las 9 de la mañana

export type Recordatorio = { clave: string; titulo: string; cuerpo: string; clase?: Ocurrencia };

/** "3, 1" -> [3, 1]; si no se entiende, los de siempre */
export function leerDias(texto: string | undefined) {
  const dias = (texto ?? "").split(/[,\s]+/).map(Number).filter((n) => Number.isInteger(n) && n > 0 && n <= 60);
  return dias.length ? [...new Set(dias)].sort((a, b) => b - a) : AVISO_DIAS;
}

const cuando = (dias: number) => (dias === 0 ? "hoy" : dias === 1 ? "mañana" : `en ${dias} días`);

/** Lo que hay que avisar AHORA. Cada uno tiene una clave: la app lo muestra una sola vez (tabla avisos). */
export function recordatoriosDeAhora(
  eventos: Evento[], materias: Materia[], horarios: Horario[], diasAntes: number[], ahora = new Date(),
): Recordatorio[] {
  const lista: Recordatorio[] = [];
  if (ahora.getHours() >= HORA_AVISO) {
    for (const e of eventos) {
      const dias = diasHasta(e.fecha, ahora);
      // si Focus estuvo cerrado el día exacto, avisa el siguiente con lo que falte (pero nunca después de la fecha)
      const toca = diasAntes.filter((d) => dias <= d && dias >= 0).sort((a, b) => a - b)[0];
      if (toca === undefined) continue;
      const materia = materias.find((m) => m.id === e.materia_id)?.nombre;
      lista.push({
        clave: `evento:${e.id}:${toca}`,
        titulo: `${e.titulo} ${cuando(dias)}`,
        cuerpo: [materia, e.hora ? `a las ${e.hora}` : null].filter(Boolean).join(", ") || TIPOS[e.tipo],
      });
    }
  }
  for (const o of clasesEntre(horarios, materias, ahora, ahora)) {
    const min = (o.inicio.getTime() - ahora.getTime()) / 60_000;
    if (min > 0 && min <= AVISO_CLASE_MIN)
      lista.push({
        clave: `clase:${o.horario.id}:${o.fecha}`,
        titulo: `${o.materia.nombre} empieza en ${Math.ceil(min)} minutos`,
        cuerpo: `De ${o.horario.inicio} a ${o.horario.fin}. Abrí Focus para iniciar la sesión.`,
        clase: o,
      });
  }
  return lista;
}

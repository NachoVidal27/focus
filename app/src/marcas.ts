// Cómo se unen las marcas de la botonera con el texto y los temas de la clase.
import type { Marca, Segmento, TipoMarca } from "./base";
import { plural } from "./formato";

/** Las líneas que se dijeron durante la marca. Si es una sola línea larga, la que venía sonando. */
export function lineasDe(marca: Marca, segmentos: Segmento[]): number[] {
  const dentro = segmentos.flatMap((s, i) => (s.inicio_s >= marca.inicio_s && s.inicio_s <= marca.fin_s ? [i] : []));
  if (dentro.length > 0) return dentro;
  const anteriores = segmentos.filter((s) => s.inicio_s < marca.inicio_s).length; // vienen ordenados
  return anteriores > 0 ? [anteriores - 1] : [];
}

export const marcasEntre = (marcas: Marca[], inicio: number, fin: number | null) =>
  marcas.filter((m) => m.inicio_s >= inicio && (fin === null || m.inicio_s < fin));

/** "2 importantes", "1 para repasar": solo los tipos que haya. */
export function contar(marcas: Marca[]): { tipo: TipoMarca; texto: string }[] {
  const n = (tipo: TipoMarca) => marcas.filter((m) => m.tipo === tipo).length;
  return [
    { tipo: "importante" as const, texto: plural(n("importante"), "importante", "importantes") },
    { tipo: "repasar" as const, texto: `${n("repasar")} para repasar` },
  ].filter((c) => n(c.tipo) > 0);
}

// La transcripción de una clase, con buscador, y el texto en vivo mientras se graba.
import { Fragment, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { TipoMarca } from "./base";
import { contenidos, type Abierta } from "./Biblioteca";
import { minuto, plural } from "./formato";
import { IconoBuscar, IconoVolver } from "./Iconos";
import { lineasDe } from "./marcas";

export type Linea = { inicio_s: number; texto: string };

/** Sin tildes ni mayúsculas, letra por letra: así las posiciones coinciden con las del texto original. */
const letras = (s: string) => [...s].map((c) => c.normalize("NFD")[0].toLowerCase());

function buscar(texto: string, buscado: string[]): number[] {
  if (buscado.length === 0) return [];
  const donde = letras(texto);
  const halladas: number[] = [];
  for (let i = 0; i + buscado.length <= donde.length; i++)
    if (buscado.every((c, j) => donde[i + j] === c)) {
      halladas.push(i);
      i += buscado.length - 1;
    }
  return halladas;
}

function resaltar(texto: string, posiciones: number[], largo: number): ReactNode {
  if (posiciones.length === 0) return texto;
  const original = [...texto];
  const partes: ReactNode[] = [];
  let desde = 0;
  for (const p of posiciones) {
    partes.push(original.slice(desde, p).join(""), <mark key={p}>{original.slice(p, p + largo).join("")}</mark>);
    desde = p + largo;
  }
  return [...partes, original.slice(desde).join("")];
}

const FILTROS = { todo: "Todo", importante: "Importantes", repasar: "Para repasar" } as const;
const MARCASTE: Record<TipoMarca, string> = { importante: "★ Marcaste importante", repasar: "Marcaste para repasar" };

/** segundo: si se llegó desde una cita del chat, a qué momento ir. */
export function VistaTranscripcion({ abierta, numero, segundo, volver }: { abierta: Abierta; numero: number; segundo?: number; volver: () => void }) {
  const [texto, setTexto] = useState("");
  const [actual, setActual] = useState(0);
  const [filtro, setFiltro] = useState<keyof typeof FILTROS>("todo");
  const caja = useRef<HTMLOListElement>(null);
  const buscado = useMemo(() => letras(texto.trim()), [texto]);

  // qué marcas tocan cada línea; "primera" es donde va el cartelito
  const marcadas = useMemo(() => {
    const m = abierta.segmentos.map(() => ({ tipos: new Set<TipoMarca>(), primera: new Set<TipoMarca>() }));
    for (const marca of abierta.marcas)
      lineasDe(marca, abierta.segmentos).forEach((linea, i) => {
        if (i === 0 && !m[linea].tipos.has(marca.tipo)) m[linea].primera.add(marca.tipo);
        m[linea].tipos.add(marca.tipo);
      });
    return m;
  }, [abierta.segmentos, abierta.marcas]);
  const halladas = useMemo(
    () => abierta.segmentos.map((s, i) => (filtro === "todo" || marcadas[i].tipos.has(filtro) ? buscar(s.texto, buscado) : [])),
    [abierta.segmentos, buscado, filtro, marcadas],
  );
  const total = halladas.reduce((n, h) => n + h.length, 0);

  // va a la coincidencia actual; Enter pasa a la siguiente
  useEffect(() => {
    const marcas = caja.current?.querySelectorAll("mark");
    marcas?.forEach((m, i) => m.classList.toggle("actual", i === actual));
    marcas?.[actual]?.scrollIntoView({ block: "center" });
  }, [halladas, actual]);

  // la frase citada: la última que empieza en ese segundo o antes (con margen, por el redondeo)
  const citada = segundo === undefined ? -1 : abierta.segmentos.filter((s) => s.inicio_s <= segundo + 0.05).length - 1;
  useEffect(() => {
    if (citada >= 0) caja.current?.querySelector(".citada")?.scrollIntoView({ block: "center" });
  }, [citada]);

  // cada tema se anuncia en la primera línea que le corresponde
  const tituloEn = new Map<number, string>();
  contenidos(abierta.temas).forEach((t, i) => {
    const linea = abierta.segmentos.findIndex((s) => s.inicio_s >= t.inicio_s);
    if (linea >= 0) tituloEn.set(linea, `Tema ${i + 1} · ${t.titulo}`);
  });

  // cada pausa se muestra donde ocurrió, antes de lo primero que se dijo después
  const pausasEn = new Map<number, string[]>();
  for (const { inicio_s, fin_s } of abierta.pausas) {
    const sigue = abierta.segmentos.findIndex((s) => s.inicio_s >= inicio_s);
    const linea = sigue >= 0 ? sigue : abierta.segmentos.length;
    const texto = `Pausado ${fin_s === null ? `desde ${minuto(inicio_s)}` : `de ${minuto(inicio_s)} a ${minuto(fin_s)}`}`;
    pausasEn.set(linea, [...(pausasEn.get(linea) ?? []), texto]);
  }
  const pausas = (linea: number) =>
    filtro === "todo" && pausasEn.get(linea)?.map((t) => <li key={t} className="linea-pausa">{t}</li>);
  const nada = filtro !== "todo" && !marcadas.some((m) => m.tipos.has(filtro));
  const clase = `${abierta.clase.materia || "Sin materia"} · Clase ${numero}`;

  return (
    <>
      <button className="volver" onClick={volver}><IconoVolver />Volver a la clase</button>
      <div>
        <div className="etiqueta">{clase}</div>
        <h1>Transcripción</h1>
      </div>
      <div className="busqueda">
        <label className="campo">
          <IconoBuscar />
          <input aria-label="Buscar en la transcripción" placeholder="Buscar en la transcripción" value={texto}
            onChange={(e) => { setTexto(e.target.value); setActual(0); }}
            onKeyDown={(e) => { if (e.key === "Enter" && total > 0) setActual((actual + 1) % total); }} />
          {buscado.length > 0 && (
            <span role="status">{total ? `${actual + 1} de ${plural(total, "resultado", "resultados")}` : "Sin resultados"}</span>
          )}
        </label>
        <div className="segmentos" role="group" aria-label="Qué mostrar">
          {(Object.keys(FILTROS) as (keyof typeof FILTROS)[]).map((f) => (
            <button key={f} aria-pressed={filtro === f} onClick={() => { setFiltro(f); setActual(0); }}>{FILTROS[f]}</button>
          ))}
        </div>
        {abierta.segmentos[0]?.pasada === "vivo" && <span className="ayuda">Es el texto en vivo: la versión final todavía no está.</span>}
      </div>
      <ol className="tarjeta lineas" ref={caja} tabIndex={0} aria-label="Texto de la clase">
        {nada && <li className="ayuda">No marcaste nada {filtro === "importante" ? "como importante" : "para repasar"} en esta clase.</li>}
        {abierta.segmentos.map((s, i) => (filtro === "todo" || marcadas[i].tipos.has(filtro)) && (
          <Fragment key={i}>
          {pausas(i)}
          <li className={[marcadas[i].tipos.has("importante") ? "importante" : marcadas[i].tipos.has("repasar") ? "repasar" : "", i === citada ? "citada" : ""].join(" ").trim() || undefined}>
            <span className="minuto">{minuto(s.inicio_s)}</span>
            <div>
              {[...marcadas[i].primera].map((t) => <span key={t} className={`marcaste ${t}`}>{MARCASTE[t]}</span>)}
              {tituloEn.has(i) && <span className="seccion">{tituloEn.get(i)}</span>}
              {resaltar(s.texto, halladas[i], buscado.length)}
            </div>
          </li>
          </Fragment>
        ))}
        {pausas(abierta.segmentos.length)}
      </ol>
    </>
  );
}

type VivoProps = {
  materia: string;
  app: string;
  cargando: boolean;
  terminando: boolean;
  pausada: boolean;
  cerrada: boolean;
  terminaA: number | null;
  silencio: boolean;
  lineas: Linea[];
  terminar: () => void;
  pausar: (si: boolean) => void;
  seguir: () => void;
  preguntas: { activas: boolean; pendientes: number; cambiar: () => void; responder: () => void };
};

export function ClaseEnVivo({ materia, app, cargando, terminando, pausada, cerrada, terminaA, silencio, lineas, terminar, pausar, seguir, preguntas }: VivoProps) {
  const [confirmar, setConfirmar] = useState(false);
  const [, latido] = useState(0);
  useEffect(() => {
    if (terminaA === null) return;
    const reloj = setInterval(() => latido((n) => n + 1), 1000);
    return () => clearInterval(reloj);
  }, [terminaA]);
  const caja = useRef<HTMLOListElement>(null);
  // ojo: scrollTo devuelve una promesa en WebView2 reciente; un efecto de React solo puede devolver
  // una función de limpieza, así que lo llamamos dentro de llaves para no devolver nada
  useEffect(() => {
    caja.current?.scrollTo({ top: caja.current.scrollHeight });
  }, [lineas]);
  return (
    <>
      <div>
        <div className={cargando || pausada || cerrada ? "etiqueta" : "etiqueta grabando"}>
          {cargando ? "Preparando la transcripción" : cerrada ? `En pausa · ${app} se cerró` : pausada ? "En pausa · no se graba ni se transcribe" : `Grabando · ${app}`}
        </div>
        <h1>{materia || "Clase sin materia"}</h1>
        <div className="bajo-titulo">
          <p>{confirmar ? "¿Terminar la clase? Se deja de grabar y arranca la transcripción final." : "El texto aparece unos segundos después de que se dice."}</p>
          {confirmar && !terminando ? (
            <div className="botones">
              <button className="secundario" onClick={() => setConfirmar(false)}>Seguir grabando</button>
              <button className="primario" onClick={terminar}>Sí, terminar</button>
            </div>
          ) : (
            <div className="botones">
              <button className="secundario" aria-pressed={preguntas.activas} onClick={preguntas.cambiar} disabled={cargando || terminando}>
                {preguntas.activas ? "Apagar preguntas" : "Activar preguntas"}
              </button>
              <button className="secundario" onClick={() => pausar(!pausada)} disabled={cargando || terminando || cerrada}>{pausada ? "Reanudar" : "Pausar"}</button>
              <button className="primario" onClick={() => setConfirmar(true)} disabled={cargando || terminando}>
                {terminando ? "Terminando…" : "Terminar clase"}
              </button>
            </div>
          )}
        </div>
      </div>
      {preguntas.pendientes > 0 && (
        <div className="aviso">
          <span>Tenés {plural(preguntas.pendientes, "pregunta sin responder", "preguntas sin responder")} de esta clase.</span>
          <button className="enlace-clase" onClick={preguntas.responder}>Responder</button>
        </div>
      )}
      {cerrada && (
        <div className="sin-audio" role="alert">
          <b>{app} se cerró</b>
          <span>La clase sigue sola cuando vuelva. Si pasan 10 minutos, la termino y guardo lo que ya se escuchó.</span>
        </div>
      )}
      {terminaA !== null && (
        <div className="sin-audio" role="alert">
          <b>Termino la clase en {minuto(Math.max(0, terminaA - Date.now()) / 1000)}</b>
          <span>{app} lleva más de 12 minutos sin sonar. Si la clase sigue, avisame.</span>
          <button className="primario" onClick={seguir}>La clase sigue</button>
        </div>
      )}
      {silencio && terminaA === null && (
        <div className="sin-audio" role="alert">
          <b>Sin audio desde hace 15 s</b>
          <span>¿Estás en la llamada y con el volumen de {app} subido?</span>
        </div>
      )}
      <ol className="tarjeta lineas" ref={caja} tabIndex={0} aria-label="Texto en vivo">
        {lineas.length === 0 && <li className="ayuda">Todavía no hay texto.</li>}
        {lineas.map((l, i) => (
          <li key={i} className="nueva"><span className="minuto">{minuto(l.inicio_s)}</span><div>{l.texto}</div></li>
        ))}
      </ol>
    </>
  );
}

// Las preguntas de opción múltiple (decisión 0008). Dos modos:
//   Estudio: de a una, con la corrección en el momento. Cada respuesta se guarda al elegirla.
//   Simulacro: todas juntas, con temporizador, y la corrección al entregar.
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  guardarRespuestas, preguntasPara, temasConPreguntas, votar, type Alcance, type Pregunta, type TemaConPreguntas,
} from "./base";
import { dia, minuto, plural } from "./formato";
import { IconoListo, IconoCerrar, IconoPulgar, IconoReloj, IconoVolver } from "./Iconos";

const POR_RONDA = 10;
const SEGUNDOS_POR_PREGUNTA = 150;
const APRUEBA_CON = 0.7;
const CANTIDADES = [5, 10, 15, 20];
const LETRAS = "ABCD";

function mezclar<T>(lista: T[]): T[] {
  const l = [...lista];
  for (let i = l.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [l[i], l[j]] = [l[j], l[i]];
  }
  return l;
}

type Comun = {
  volver: () => void;
  verEnClase: (p: Pregunta) => void; // abre el resumen (o la transcripción) donde se explicó
  error: (e: unknown) => void;
};

function Modos({ simulacro, cambiar }: { simulacro: boolean; cambiar: () => void }) {
  return (
    <div className="segmentos" role="group" aria-label="Tipo de cuestionario">
      <button aria-pressed={!simulacro} onClick={() => simulacro && cambiar()}>Estudio</button>
      <button aria-pressed={simulacro} onClick={() => !simulacro && cambiar()}>Simulacro de evaluación</button>
    </div>
  );
}

const EnlaceClase = ({ p, abrir, children }: { p: Pregunta; abrir: (p: Pregunta) => void; children: ReactNode }) => (
  <button className="enlace-clase" onClick={() => abrir(p)}>{children} · min {minuto(p.inicio_s)}</button>
);

function Votos({ pregunta, error }: { pregunta: Pregunta; error: (e: unknown) => void }) {
  const [voto, setVoto] = useState(pregunta.voto);
  const elegir = (v: 1 | -1) => {
    const nuevo = voto === v ? null : v; // apretarlo de nuevo lo saca
    votar(pregunta.id, nuevo).then(() => setVoto(nuevo)).catch(error);
  };
  return (
    <div className="votos">
      <span className="ayuda" role="status">
        {voto === 1 ? "Van a venir más como esta." : voto === -1 ? "No la vas a ver más." : "¿Te sirvió la pregunta?"}
      </span>
      <button aria-label="Me sirvió" aria-pressed={voto === 1} onClick={() => elegir(1)}><IconoPulgar /></button>
      <button aria-label="No me sirvió" aria-pressed={voto === -1} onClick={() => elegir(-1)}><IconoPulgar abajo /></button>
    </div>
  );
}

// ---------- estudio ----------

type EstudioProps = Comun & {
  alcance: Alcance;
  titulo: string;
  enClase: boolean; // son las que llegaron en la clase que se está dando
  irASimulacro: () => void;
  otraRonda: () => void;
};

export function Estudio({ alcance, titulo, enClase, volver, irASimulacro, otraRonda, verEnClase, error }: EstudioProps) {
  const [preguntas, setPreguntas] = useState<Pregunta[] | null>(null);
  const [actual, setActual] = useState(0);
  const [elegidas, setElegidas] = useState<number[]>([]);
  const encabezado = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    preguntasPara(alcance).then((ps) => setPreguntas(ps.slice(0, POR_RONDA))).catch((e) => { setPreguntas([]); error(e); });
  }, []);
  useEffect(() => { if (actual > 0) encabezado.current?.focus(); }, [actual]);

  if (!preguntas) return null;
  const p = preguntas[actual];
  const elegida = elegidas[actual];
  const respondida = elegida !== undefined;
  const aciertos = preguntas.filter((x, i) => elegidas[i] === x.correcta).length;

  function responder(opcion: number) {
    if (respondida) return;
    setElegidas([...elegidas, opcion]);
    guardarRespuestas([{ pregunta: p, elegida: opcion }], enClase ? "vivo" : "estudio").catch(error);
  }

  const arriba = (
    <div className="navegacion">
      <button className="volver" onClick={volver}><IconoVolver />{enClase ? "Volver a la clase" : "Salir del cuestionario"}</button>
      {!enClase && <Modos simulacro={false} cambiar={irASimulacro} />}
    </div>
  );

  if (!p)
    return (
      <>
        {arriba}
        <section className="tarjeta estado cuestionario">
          {preguntas.length === 0 ? (
            <>
              <h2>No hay preguntas para mostrar</h2>
              <p className="ayuda">{enClase ? "Ya respondiste todas las que llegaron en esta clase." : "Se crean solas cuando termina de procesarse cada clase."}</p>
              <button className="primario" onClick={volver}>Volver</button>
            </>
          ) : (
            <>
              <div className="etiqueta">{titulo}</div>
              <div className="nota">{aciertos}<span> / {preguntas.length}</span></div>
              <p>{aciertos === preguntas.length ? "Todas bien."
                : "Las que fallaste quedan para repasar: vuelven a salir primero hasta que las aciertes otro día."}</p>
              <div className="botones">
                <button className="primario" onClick={volver}>{enClase ? "Volver a la clase" : "Listo"}</button>
                {!enClase && <button className="secundario" onClick={otraRonda}>Otra ronda</button>}
              </div>
            </>
          )}
        </section>
      </>
    );

  return (
    <>
      {arriba}
      <div className="cuestionario">
        <div>
          <div className="titulo-tarjeta">
            <span className="etiqueta">{titulo}</span>
            <b className="cuantas">{actual + 1} de {preguntas.length}</b>
          </div>
          <div className="avance" aria-hidden="true">
            {preguntas.map((x, i) => (
              <i key={x.id} className={i < elegidas.length ? (elegidas[i] === x.correcta ? "bien" : "mal") : i === actual ? "actual" : undefined} />
            ))}
          </div>
        </div>
        {p.repasar > 0 && <span className="chip importante">Para repasar</span>}
        <h1 ref={encabezado} tabIndex={-1}>{p.enunciado}</h1>
        <div className="opciones">
          {p.opciones.map((o, i) => {
            const como = !respondida ? "" : i === p.correcta ? "bien" : i === elegida ? "mal" : "";
            const rotulo = !respondida ? null : i === elegida ? `Tu respuesta · ${i === p.correcta ? "correcta" : "incorrecta"}` : i === p.correcta ? "Correcta" : null;
            return (
              <button key={i} className={`respuesta ${como}`} aria-disabled={respondida} onClick={() => responder(i)}>
                <span className="letra">{LETRAS[i]}</span><span className="texto">{o}</span>{rotulo && <small>{rotulo}</small>}
              </button>
            );
          })}
        </div>
        {respondida && (
          <>
            <section className="tarjeta devolucion" role="status">
              <b className={elegida === p.correcta ? "texto-bien" : "mal"}>{elegida === p.correcta ? "¡Bien!" : "No era esa"}</b>
              <p>{p.explicacion}</p>
              <div className="pie-devolucion">
                {enClase ? <span className="ayuda">Se explicó en el min {minuto(p.inicio_s)}</span>
                  : <EnlaceClase p={p} abrir={verEnClase}>{p.tema_id ? "Ver en el resumen" : "Ver en la clase"}</EnlaceClase>}
                <Votos key={p.id} pregunta={p} error={error} />
              </div>
            </section>
            <div className="pie">
              <button className="primario" autoFocus onClick={() => setActual(actual + 1)}>
                {actual + 1 < preguntas.length ? "Siguiente pregunta" : "Ver resultado"}
              </button>
            </div>
          </>
        )}
      </div>
    </>
  );
}

// ---------- simulacro ----------

type SimulacroProps = Comun & {
  materias: string[];
  materiaInicial: string;
  temaInicial: number | null;
  claseInicial: number | null;
  irAEstudio: () => void;
  alRendir: (si: boolean) => void; // para preguntar antes de salir en la mitad
};
type Examen = { preguntas: Pregunta[]; limite_s: number; empezo: number };

export function Simulacro(props: SimulacroProps) {
  const { materias, materiaInicial, temaInicial, claseInicial, volver, irAEstudio, alRendir, verEnClase, error } = props;
  const [materia, setMateria] = useState(materiaInicial);
  const [temas, setTemas] = useState<TemaConPreguntas[] | null>(null);
  const [marcados, setMarcados] = useState<Set<number>>(new Set());
  const [cantidad, setCantidad] = useState(10);
  const [examen, setExamen] = useState<Examen | null>(null);
  const [final, setFinal] = useState<{ elegidas: (number | null)[]; usado_s: number } | null>(null);

  useEffect(() => {
    let vigente = true;
    temasConPreguntas(materia).then((ts) => {
      if (!vigente) return;
      const deInicio = ts.filter((t) => (temaInicial !== null ? t.id === temaInicial : t.clase_id === claseInicial));
      setTemas(ts);
      setMarcados(new Set((deInicio.length ? deInicio : ts).map((t) => t.id)));
    }).catch(error);
    return () => { vigente = false; };
  }, [materia]);
  useEffect(() => () => alRendir(false), []);

  const hay = (temas ?? []).filter((t) => marcados.has(t.id)).reduce((n, t) => n + t.cuantas, 0);
  const van = Math.min(cantidad, hay);

  async function empezar() {
    try {
      const todas = mezclar((await preguntasPara({ materia })).filter((p) => p.tema_id !== null && marcados.has(p.tema_id)));
      // una de cada tema por vuelta, para que el simulacro los cubra a todos por igual
      const porTema = new Map<number, Pregunta[]>();
      for (const p of todas) porTema.set(p.tema_id!, [...(porTema.get(p.tema_id!) ?? []), p]);
      const elegidas: Pregunta[] = [];
      while (elegidas.length < Math.min(cantidad, todas.length))
        for (const grupo of porTema.values()) {
          const p = grupo.pop();
          if (p && elegidas.length < cantidad) elegidas.push(p);
        }
      setFinal(null);
      setExamen({ preguntas: mezclar(elegidas), limite_s: elegidas.length * SEGUNDOS_POR_PREGUNTA, empezo: Date.now() });
      alRendir(true);
    } catch (e) {
      error(e);
    }
  }

  function entregar(elegidas: (number | null)[]) {
    if (!examen || final) return;
    setFinal({ elegidas, usado_s: Math.min(examen.limite_s, (Date.now() - examen.empezo) / 1000) });
    alRendir(false);
    guardarRespuestas(examen.preguntas.map((p, i) => ({ pregunta: p, elegida: elegidas[i] })), "simulacro").catch(error);
  }

  if (examen && final)
    return <Resultado examen={examen} {...final} volver={volver} repetir={() => setExamen(null)} verEnClase={verEnClase} />;
  if (examen) return <Rendir examen={examen} salir={volver} entregar={entregar} />;

  const grupos = [...new Set((temas ?? []).map((t) => t.clase_id))];
  return (
    <>
      <div className="navegacion">
        <button className="volver" onClick={volver}><IconoVolver />Volver</button>
        <Modos simulacro cambiar={irAEstudio} />
      </div>
      <div>
        <div className="etiqueta">Simulacro de evaluación</div>
        <h1>Armá tu simulacro</h1>
      </div>
      <div className="dos-columnas">
        <section className="tarjeta">
          <label className="materia-simulacro">
            <span className="nombre-campo">Materia</span>
            <select className="campo" value={materia} onChange={(e) => { setTemas(null); setMateria(e.target.value); }}>
              {materias.map((m) => <option key={m} value={m}>{m || "Sin materia"}</option>)}
            </select>
          </label>
          <div className="titulo-tarjeta">
            <h2>Temas</h2>
            {temas && temas.length > 0 && (
              <button className="enlace-clase" onClick={() => setMarcados(new Set(marcados.size === temas.length ? [] : temas.map((t) => t.id)))}>
                {marcados.size === temas.length ? "Sacar todos" : "Elegir todos"}
              </button>
            )}
          </div>
          {temas?.length === 0 && <p className="ayuda">Esta materia todavía no tiene preguntas. Se crean solas cuando termina de procesarse cada clase.</p>}
          {grupos.map((g) => (
            <div key={g} className="grupo-temas">
              <div className="etiqueta">{dia(temas!.find((t) => t.clase_id === g)!.dia_clase)}</div>
              {temas!.filter((t) => t.clase_id === g).map((t) => (
                <label key={t.id} className="tema-simulacro">
                  <input type="checkbox" className="interruptor" checked={marcados.has(t.id)} onChange={(e) => {
                    const s = new Set(marcados);
                    if (e.target.checked) s.add(t.id); else s.delete(t.id);
                    setMarcados(s);
                  }} />
                  <span>{t.titulo}</span>
                  <small className="ayuda">{plural(t.cuantas, "pregunta", "preguntas")}</small>
                </label>
              ))}
            </div>
          ))}
        </section>
        <section className="tarjeta">
          <h2>Cantidad de preguntas</h2>
          <div><div className="segmentos" role="group" aria-label="Cantidad de preguntas">
            {CANTIDADES.map((c) => <button key={c} aria-pressed={cantidad === c} onClick={() => setCantidad(c)}>{c}</button>)}
          </div></div>
          {hay > 0 && hay < cantidad && <p className="ayuda">Los temas elegidos tienen {plural(hay, "pregunta", "preguntas")}: el simulacro va a usar todas.</p>}
          <div className="etiqueta">Tiempo</div>
          <div className="reloj-grande">{minuto(van * SEGUNDOS_POR_PREGUNTA)}</div>
          <p className="ayuda">Dos minutos y medio por pregunta. Al llegar a cero se entrega solo. Se aprueba con {APRUEBA_CON * 100}%, y la corrección aparece al final.</p>
          <div className="pie"><button className="primario" disabled={van === 0} onClick={empezar}>Empezar simulacro</button></div>
        </section>
      </div>
    </>
  );
}

function Rendir({ examen, salir, entregar }: { examen: Examen; salir: () => void; entregar: (e: (number | null)[]) => void }) {
  const { preguntas, limite_s, empezo } = examen;
  const [elegidas, setElegidas] = useState<(number | null)[]>(() => preguntas.map(() => null));
  const [actual, setActual] = useState(0);
  const [confirmar, setConfirmar] = useState(false);
  const [quedan, setQuedan] = useState(limite_s);
  const ultimas = useRef(elegidas); // el temporizador entrega lo último que se eligió
  ultimas.current = elegidas;

  useEffect(() => {
    const reloj = setInterval(() => {
      const faltan = limite_s - (Date.now() - empezo) / 1000;
      setQuedan(Math.max(0, faltan));
      if (faltan <= 0) entregar(ultimas.current);
    }, 500);
    return () => clearInterval(reloj);
  }, []);

  const respondidas = elegidas.filter((e) => e !== null).length;
  const sinResponder = preguntas.length - respondidas;
  const irA = (i: number) => {
    setActual(i);
    document.getElementById(`pregunta-${i}`)?.scrollIntoView({ block: "start" });
  };
  return (
    <>
      <div className="navegacion">
        <button className="volver" onClick={salir}><IconoVolver />Salir del simulacro</button>
        <div className={quedan <= 60 ? "temporizador poco" : "temporizador"} role="timer">
          <IconoReloj /><b>{minuto(Math.ceil(quedan))}</b><small>de {minuto(limite_s)}</small>
        </div>
      </div>
      <div>
        <div className="etiqueta">Simulacro de evaluación · {plural(preguntas.length, "pregunta", "preguntas")}</div>
        <h1>Respondé todo y corregí al final</h1>
      </div>
      <div className="rendir">
        <div className="preguntas-simulacro">
          {preguntas.map((p, n) => (
            <section key={p.id} id={`pregunta-${n}`} className="tarjeta" role="radiogroup" aria-labelledby={`enunciado-${n}`}>
              <h2 id={`enunciado-${n}`}><span>{n + 1}.</span> {p.enunciado}</h2>
              {p.opciones.map((o, i) => (
                <button key={i} role="radio" aria-checked={elegidas[n] === i} className="respuesta chica" onClick={() => {
                  setElegidas(elegidas.map((e, j) => (j === n ? i : e)));
                  setActual(n);
                  setConfirmar(false);
                }}>
                  <span className="letra">{LETRAS[i]}</span><span className="texto">{o}</span>
                </button>
              ))}
            </section>
          ))}
        </div>
        <aside className="tarjeta">
          <div className="etiqueta">Preguntas</div>
          <div className="grilla-preguntas">
            {preguntas.map((p, i) => (
              <button key={p.id} className={elegidas[i] !== null ? "hecha" : undefined} aria-current={i === actual ? "true" : undefined}
                aria-label={`Pregunta ${i + 1}, ${elegidas[i] !== null ? "respondida" : "sin responder"}`} onClick={() => irA(i)}>{i + 1}</button>
            ))}
          </div>
          <p className="ayuda" role="status">
            {confirmar ? `Te ${sinResponder === 1 ? "falta 1 pregunta" : `faltan ${sinResponder} preguntas`}: ${sinResponder === 1 ? "cuenta" : "cuentan"} como error. ¿Entregar igual?`
              : `${respondidas} de ${preguntas.length} respondidas. La corrección aparece al entregar.`}
          </p>
          <button className="primario" onClick={() => (sinResponder && !confirmar ? setConfirmar(true) : entregar(elegidas))}>
            {confirmar ? "Entregar igual" : "Entregar"}
          </button>
        </aside>
      </div>
    </>
  );
}

type ResultadoProps = {
  examen: Examen; elegidas: (number | null)[]; usado_s: number; volver: () => void; repetir: () => void; verEnClase: (p: Pregunta) => void;
};

function Resultado({ examen: { preguntas }, elegidas, usado_s, volver, repetir, verEnClase }: ResultadoProps) {
  const bien = preguntas.filter((p, i) => elegidas[i] === p.correcta).length;
  const aprobado = bien / preguntas.length >= APRUEBA_CON;
  const porcentaje = Math.floor((100 * bien) / preguntas.length); // hacia abajo: 69,9% no se muestra como 70%
  const repasar = [...new Set(preguntas.filter((p, i) => elegidas[i] !== p.correcta).map((p) => p.tema))];
  return (
    <>
      <div className="navegacion">
        <button className="volver" onClick={volver}><IconoVolver />Volver</button>
        <button className="secundario" onClick={repetir}>Hacer otro simulacro</button>
      </div>
      <section className="tarjeta resultado">
        <div>
          <div className="etiqueta">Resultado del simulacro</div>
          <div className="nota">{bien}<span> / {preguntas.length}</span></div>
        </div>
        <i className="divisor" />
        <div><div className="etiqueta">Tiempo</div><b>{minuto(usado_s)}</b></div>
        <div><div className="etiqueta">Aprobado</div><b className={aprobado ? "texto-bien" : "mal"}>{aprobado ? "Sí" : "No"}, con {porcentaje}%</b></div>
        <div className="temas-repasar"><div className="etiqueta">Para repasar</div><p>{repasar.length ? repasar.join(" · ") : "Nada: todas bien"}</p></div>
      </section>
      <h2>Corrección pregunta por pregunta</h2>
      <ol className="correccion">
        {preguntas.map((p, i) => {
          const elegida = elegidas[i];
          const acerto = elegida === p.correcta;
          return (
            <li key={p.id} className={acerto ? "bien" : "mal"}>
              <span className="signo" role="img" aria-label={acerto ? "Correcta" : "Incorrecta"}>{acerto ? <IconoListo /> : <IconoCerrar />}</span>
              <div>
                <b>{i + 1}. {p.enunciado}</b>
                <p>
                  {elegida === null ? "No la respondiste. " : <>Elegiste <b>{p.opciones[elegida]}</b>. </>}
                  {!acerto && <>La correcta es <b>{p.opciones[p.correcta]}</b>. </>}
                  {p.explicacion}
                </p>
                {!acerto && <EnlaceClase p={p} abrir={verEnClase}>Repasar en el resumen</EnlaceClase>}
              </div>
            </li>
          );
        })}
      </ol>
    </>
  );
}

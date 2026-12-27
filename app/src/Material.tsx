// Una materia de la biblioteca: sus clases, el material que subió el usuario y el glosario (decisión 0011; mockups
// material, glosario y chat-con-material). El motor lee los archivos; acá solo se eligen y se muestra cómo van.
import { open } from "@tauri-apps/plugin-dialog";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  glosarioDe, guardarTerminos, LETRAS_GLOSARIO, materialesDe, sugeridosDe, type Material, type Sugerido, type TipoMaterial,
} from "./base";
import { dolares, plural } from "./formato";
import { IconoCerrar, IconoMas } from "./Iconos";
import { enviar, escucharMotor } from "./motor";

export type Pestana = "clases" | "material" | "glosario";

type Props = {
  materia: string;
  pestana: Pestana;
  cambiar: (p: Pestana) => void;
  cuantasClases: number;
  hayClave: boolean;
  alGastar: () => void;
  error: (e: unknown) => void;
  children: ReactNode; // la lista de clases
};

type Avance = Record<number, { hechas: number; total: number }>;

export function PantallaMateria({ materia, pestana, cambiar, cuantasClases, hayClave, alGastar, error, children }: Props) {
  const [materiales, setMateriales] = useState<Material[] | null>(null);
  const [terminos, setTerminos] = useState<string[] | null>(null);
  const [sugeridos, setSugeridos] = useState<Sugerido[]>([]);
  const [avance, setAvance] = useState<Avance>({});
  const alGastarActual = useRef(alGastar);
  alGastarActual.current = alGastar;

  async function leer() {
    const [m, t, s] = await Promise.all([materialesDe(materia), glosarioDe(materia), sugeridosDe(materia)]);
    setMateriales(m);
    setTerminos(t);
    setSugeridos(s);
  }

  useEffect(() => {
    leer().catch(error);
    const escucha = escucharMotor((e) => {
      if (e.evento !== "material" || e.materia !== materia) return;
      const { id, hechas, total } = e;
      setAvance(({ [id]: _, ...otros }) => (hechas !== undefined && total !== undefined ? { ...otros, [id]: { hechas, total } } : otros));
      leer().catch(error);
      alGastarActual.current();
    });
    return () => { escucha.then((f) => f()); };
  }, [materia]);

  /** Agrega los que entran y los devuelve: Whisper no lee un glosario más largo. */
  async function agregar(nuevos: string[]) {
    const lista = [...(terminos ?? [])];
    const entran: string[] = [];
    for (const t of limpios(nuevos)) {
      if (lista.some((x) => x.toLowerCase() === t.toLowerCase())) continue;
      if (letrasDe([...lista, t]) > LETRAS_GLOSARIO) break;
      lista.push(t);
      entran.push(t);
    }
    await guardarTerminos(materia, entran, true);
    await leer();
    return entran;
  }
  const sacar = (ts: string[]) => guardarTerminos(materia, ts, false).then(leer).catch(error);

  const nombres: [Pestana, string, number | null][] = [
    ["clases", "Clases", cuantasClases], ["material", "Material", materiales?.length ?? null], ["glosario", "Glosario", terminos?.length ?? null],
  ];
  return (
    <>
      <div>
        <div className="etiqueta">Biblioteca</div>
        <h1>{materia}</h1>
      </div>
      <div className="segmentos pestanas" role="group" aria-label="Qué ver de la materia">
        {nombres.map(([p, nombre, n]) => (
          <button key={p} aria-pressed={p === pestana} onClick={() => cambiar(p)}>{nombre}<small>{n ?? ""}</small></button>
        ))}
      </div>
      {pestana === "clases" && children}
      {pestana === "material" && materiales && (
        <>
          <Grupo tipo="evaluacion" titulo="Evaluaciones anteriores" {...{ materia, materiales, avance, hayClave, error }}
            ayuda="Focus las usa como ejemplo para que las preguntas se parezcan a las de tu docente, y podés consultarlas en el chat."
            vacio="Parciales y exámenes de otros años, con o sin solución." />
          <Grupo tipo="academico" titulo="Material académico" {...{ materia, materiales, avance, hayClave, error }}
            ayuda="Diapositivas, resúmenes y bibliografía. El chat los usa junto con tus clases y te dice de dónde sacó cada cosa."
            vacio="Todavía no agregaste nada. También sirve para sugerirte términos del glosario." />
        </>
      )}
      {pestana === "glosario" && terminos && <Glosario {...{ terminos, sugeridos, agregar, sacar, error }} />}
    </>
  );
}

// ---------- material ----------

type GrupoProps = {
  tipo: TipoMaterial; titulo: string; ayuda: string; vacio: string; materia: string; materiales: Material[]; avance: Avance; hayClave: boolean;
  error: (e: unknown) => void;
};

function Grupo({ tipo, titulo, ayuda, vacio, materia, materiales, avance, hayClave, error }: GrupoProps) {
  const propios = materiales.filter((m) => m.tipo === tipo);

  async function elegir() {
    try {
      const rutas = await open({ multiple: true, title: titulo, filters: [{ name: "PDF, PowerPoint o Word", extensions: ["pdf", "pptx", "docx"] }] });
      if (rutas?.length) await enviar({ cmd: "material", accion: "agregar", materia, tipo, rutas });
    } catch (e) {
      error(e);
    }
  }

  return (
    <section className="grupo-material" aria-label={titulo}>
      <header>
        <div>
          <h2>{titulo}</h2>
          <p className="ayuda">{ayuda}</p>
        </div>
        <button className="secundario chico" onClick={elegir}>Agregar archivos</button>
      </header>
      {propios.length === 0 ? <p className="ayuda hundido">{vacio} Podés subir PDF, PowerPoint (.pptx) o Word (.docx).</p> : (
        <ul className="filas">
          {propios.map((m) => <Archivo key={m.id} m={m} avance={avance[m.id]} hayClave={hayClave} error={error} />)}
        </ul>
      )}
    </section>
  );
}

// lo mismo que calcula el motor antes de pedirlo (estimar_lectura en claude.py)
const costoDeLeer = (paginas: number) => (paginas * (4600 * 0.1 + 1500 * 0.5)) / 1e6;

function Archivo({ m, avance, hayClave, error }: { m: Material; avance?: { hechas: number; total: number }; hayClave: boolean; error: (e: unknown) => void }) {
  const [quitando, setQuitando] = useState(false);
  const pedir = (accion: "abrir" | "leer" | "quitar") => enviar({ cmd: "material", accion, id: m.id }).catch(error);
  const [una, varias] = m.formato === "pptx" ? ["diapositiva", "diapositivas"] : ["página", "páginas"];
  const n = m.faltan.length;
  const costo = costoDeLeer(n);
  const [aaaa, mm, dd] = m.agregado.slice(0, 10).split("-");

  let detalle = <small>{[m.paginas !== null && plural(m.paginas, una, varias), `agregado el ${dd}/${mm}/${aaaa}`].filter(Boolean).join(" · ")}</small>;
  if (m.estado === "leyendo") detalle = <small role="status">Leyendo…{avance && ` ${avance.hechas} de ${avance.total} ${varias}`}</small>;
  else if (m.error) detalle = <small className="falta">{m.error}</small>;
  else if (n > 0)
    detalle = (
      <small className="falta">
        {n} de {plural(m.paginas ?? n, una, varias)} {n === 1 ? "es una imagen y no se pudo leer" : "son imágenes y no se pudieron leer"}
        {m.formato !== "pdf" && ". Para leerlas, guardá el archivo como PDF y agregalo"}
      </small>
    );

  return (
    <li className="fila-archivo">
      <button className="abrir-archivo" title="Abrir el archivo" onClick={() => pedir("abrir")}>
        <span className="formato">{m.formato.toUpperCase()}</span>
        <span className="fila-texto"><b>{m.nombre}</b>{detalle}</span>
      </button>
      {quitando ? (
        <>
          <button className="secundario chico peligro" onClick={() => { setQuitando(false); pedir("quitar"); }}>Sí, quitarlo</button>
          <button className="secundario chico" autoFocus onClick={() => setQuitando(false)}>No</button>
        </>
      ) : (
        <>
          {m.estado === "listo" && n > 0 && m.formato === "pdf" && (
            <button className="secundario chico" disabled={!hayClave} title={hayClave ? undefined : "Primero cargá la clave de Claude en Configuración"}
              onClick={() => pedir("leer")}>
              Leer con Claude<span className="costo">&nbsp;· {costo < 0.01 ? "menos de US$ 0,01" : `unos ${dolares(costo)}`}</span>
            </button>
          )}
          <button className="quitar" aria-label={`Quitar ${m.nombre}`} title="Quitar" onClick={() => setQuitando(true)}><IconoCerrar /></button>
        </>
      )}
    </li>
  );
}

// ---------- glosario ----------

const limpios = (ts: string[]) => ts.map((t) => t.trim().replace(/\s+/g, " ")).filter(Boolean);
const letrasDe = (terminos: string[]) => terminos.join(", ").length;

type GlosarioProps = {
  terminos: string[]; sugeridos: Sugerido[]; agregar: (ts: string[]) => Promise<string[]>; sacar: (ts: string[]) => void; error: (e: unknown) => void;
};

function Glosario({ terminos, sugeridos, agregar, sacar, error }: GlosarioProps) {
  const [texto, setTexto] = useState("");
  const [aviso, setAviso] = useState<string | null>(null);
  const usado = Math.round((letrasDe(terminos) / LETRAS_GLOSARIO) * 100);

  /** Los que no entran no se pierden: quedan en el campo, o entre los sugeridos. */
  async function sumar(nuevos: string[], delCampo: boolean) {
    try {
      const estan = new Set([...terminos, ...(await agregar(nuevos))].map((t) => t.toLowerCase()));
      const quedan = limpios(nuevos).filter((t) => !estan.has(t.toLowerCase()));
      if (delCampo) setTexto(quedan.join(", "));
      setAviso(quedan.length > 0 ? "No hay lugar para más términos: sacá alguno que ya no haga falta." : null);
    } catch (e) {
      error(e);
    }
  }

  const archivos = [...new Set(sugeridos.map((s) => s.material))];
  return (
    <>
      {sugeridos.length > 0 && (
        <section className="tarjeta glosario sugerencias">
          <div className="titulo-tarjeta">
            <div>
              <h2>Sugeridos de tu material</h2>
              <p className="ayuda">Salen de {archivos.length === 1 ? `“${archivos[0]}”` : `${archivos.length} archivos`}. Agregá los que se dicen en clase.</p>
            </div>
            <button className="secundario chico" onClick={() => sumar(sugeridos.map((s) => s.termino), false)}>Agregar todos</button>
          </div>
          <ul className="terminos">
            {sugeridos.map(({ termino }) => (
              <li key={termino} className="termino sugerido">
                {termino}
                <button className="si" aria-label={`Agregar ${termino}`} title="Agregar" onClick={() => sumar([termino], false)}><IconoMas /></button>
                <button aria-label={`Descartar ${termino}`} title="Descartar" onClick={() => sacar([termino])}><IconoCerrar /></button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <section className="tarjeta glosario">
        <div>
          <h2>Términos de la materia</h2>
          <p className="ayuda">Siglas, nombres propios y palabras técnicas, escritos como querés verlos. Ayudan a Whisper a reconocerlos, desde la próxima clase.</p>
        </div>
        <form className="en-linea" onSubmit={(e) => { e.preventDefault(); sumar(texto.split(","), true); }}>
          <input className="campo" placeholder="Agregar término, o varios separados por comas" aria-label="Agregar término" value={texto}
            onChange={(e) => setTexto(e.target.value)} />
          <button className="secundario" disabled={!texto.trim()}>Agregar</button>
        </form>
        {aviso && <p className="texto-mal" role="alert">{aviso}</p>}
        {terminos.length > 0 && (
          <ul className="terminos">
            {terminos.map((t) => (
              <li key={t} className="termino">
                {t}
                <button aria-label={`Sacar ${t}`} title="Sacar" onClick={() => { setAviso(null); sacar([t]); }}><IconoCerrar /></button>
              </li>
            ))}
          </ul>
        )}
        <div className="uso">
          <span className="ayuda">Espacio usado</span>
          <div className="medidor"><div style={{ width: `${Math.min(100, usado)}%` }} /></div>
          <span className="ayuda">{usado}% · entran unos 40 términos</span>
        </div>
      </section>
    </>
  );
}

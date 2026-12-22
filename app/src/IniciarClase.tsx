// Iniciar sesión de clase: qué clase es y de qué app sale el audio.
import { useEffect, useState } from "react";
import { IDIOMAS, type Idioma, type Materia } from "./base";
import { nombreApp } from "./formato";
import { IconoVolver } from "./Iconos";
import { enviar, type AppConAudio } from "./motor";

type Props = {
  materias: Materia[];
  materiaInicial: string | null; // la última que se intentó empezar
  apps: AppConAudio[];
  appInicial: string;
  ocupada: string | null; // por qué no se puede empezar ahora
  empezar: (materia: string, app: string, idioma: Idioma) => void;
  volver: () => void;
};

const SIEMPRE = ["Zoom.exe", "chrome.exe", "Discord.exe"];
const igual = (a: string, b: string) => a.toLowerCase() === b.toLowerCase();

/** Las apps para elegir: las de siempre, la preferida y las que tienen audio ahora, sin repetir. */
export function opcionesDeApp(apps: AppConAudio[], elegida: string): string[] {
  const todas = [...SIEMPRE, elegida, ...apps.map((a) => a.nombre)];
  return todas.filter((n, i) => todas.findIndex((m) => igual(m, n)) === i);
}

export function IniciarClase({ materias, materiaInicial, apps, appInicial, ocupada, empezar, volver }: Props) {
  // null = "otra materia": se escribe el nombre
  const conocida = materias.some((m) => m.nombre === materiaInicial);
  const [materia, setMateria] = useState(materiaInicial === null ? (materias[0]?.nombre ?? null) : conocida ? materiaInicial : null);
  const [otra, setOtra] = useState(conocida ? "" : (materiaInicial ?? ""));
  const [app, setApp] = useState(appInicial);
  const [idiomaOtra, setIdiomaOtra] = useState<Idioma>("es");
  // la materia conocida ya tiene su idioma (Ajustes); para "otra materia" se elige acá (decisión 0007)
  const idioma = materias.find((m) => m.nombre === materia)?.idioma ?? idiomaOtra;

  // mientras se elige, preguntamos cada tanto qué apps están sonando
  useEffect(() => {
    const preguntar = () => enviar({ cmd: "apps" }).catch(() => {});
    preguntar();
    const reloj = setInterval(preguntar, 3000);
    return () => clearInterval(reloj);
  }, []);

  const abierta = (nombre: string) => apps.find((a) => igual(a.nombre, nombre));
  const detalle = (nombre: string) => {
    const a = abierta(nombre);
    if (!a) return "Sin audio por ahora";
    if (a.sonando) return "Sonando ahora";
    return igual(nombre, "chrome.exe") ? "Todas las pestañas" : "Abierta";
  };

  return (
    <>
      <button className="volver" onClick={volver}><IconoVolver />Volver al panel</button>
      <div>
        <div className="etiqueta">Nueva sesión</div>
        <h1>Iniciar sesión de clase</h1>
      </div>
      <form className="dos-columnas" onSubmit={(e) => { e.preventDefault(); empezar(materia ?? otra.trim(), app, idioma); }}>
        <section className="tarjeta" aria-labelledby="que-clase">
          <h2 id="que-clase">1. ¿Qué clase es?</h2>
          {materias.length > 0 && <div className="etiqueta">Tus materias</div>}
          {materias.map((m) => (
            <Opcion key={m.nombre} grupo="materia" elegida={materia === m.nombre} alElegir={() => setMateria(m.nombre)}
              titulo={m.nombre} color={m.color} />
          ))}
          <Opcion grupo="materia" elegida={materia === null} alElegir={() => setMateria(null)}
            titulo="Otra materia o clase extra" detalle="Escribís el nombre, o la dejás sin materia" color="var(--neutro)" />
          {materia === null && (
            <div className="en-linea otra-materia">
              <input className="campo" aria-label="Nombre de la materia" placeholder="Nombre de la materia"
                value={otra} onChange={(e) => setOtra(e.target.value)} />
              <select className="campo" aria-label="Idioma de la clase" value={idiomaOtra} onChange={(e) => setIdiomaOtra(e.target.value as Idioma)}>
                {(Object.keys(IDIOMAS) as Idioma[]).map((i) => <option key={i} value={i}>{IDIOMAS[i]}</option>)}
              </select>
            </div>
          )}
          {materia !== null && idioma !== "es" && <p className="ayuda">Esta materia se transcribe en {IDIOMAS[idioma].toLowerCase()}.</p>}
        </section>

        <section className="tarjeta" aria-labelledby="que-audio">
          <h2 id="que-audio">2. ¿De dónde sale el audio?</h2>
          <div className="grilla-apps">
            {opcionesDeApp(apps, appInicial).map((n) => (
              <Opcion key={n} grupo="app" elegida={igual(app, n)} alElegir={() => setApp(n)} titulo={nombreApp(n)} detalle={detalle(n)} />
            ))}
          </div>
          <div className="hundido prueba-audio" role="status">
            <span>Prueba de audio</span>
            {abierta(app)?.sonando
              ? <b className="texto-bien">Se escucha {nombreApp(app)}</b>
              : <b className="ayuda">{nombreApp(app)} todavía no suena</b>}
          </div>
          <p className="ayuda">Focus escucha solo la app que elijas. Si es un navegador, se escuchan todas sus pestañas.</p>
          <div className="pie">
            {ocupada && <span className="ayuda">{ocupada}</span>}
            <button className="primario" disabled={!!ocupada}>Empezar y minimizar</button>
          </div>
        </section>
      </form>
    </>
  );
}

type OpcionProps = { grupo: string; elegida: boolean; alElegir: () => void; titulo: string; detalle?: string; color?: string };

function Opcion({ grupo, elegida, alElegir, titulo, detalle, color }: OpcionProps) {
  return (
    <label className="opcion">
      {color && <span className="cuadrado" style={{ background: color }} />}
      <span className="fila-texto">
        <b>{titulo}</b>
        {detalle && <small>{detalle}</small>}
      </span>
      <input type="radio" name={grupo} checked={elegida} onChange={alElegir} />
    </label>
  );
}

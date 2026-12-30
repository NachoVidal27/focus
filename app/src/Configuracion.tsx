// Apariencia, clave de Claude, tope de gasto y app de audio. La clave va directo al motor, que la comprueba
// y la guarda en el Administrador de credenciales de Windows: nunca pasa por la base ni se vuelve a mostrar.
import { useState, type CSSProperties } from "react";
import { ACENTOS, TEMAS, type Apariencia } from "./apariencia";
import { guardarTope, TOPE_USD, type Gasto } from "./base";
import { dolares, mesActual, nombreApp } from "./formato";
import { enviar } from "./motor";

export type EstadoClave = { estado: "falta" | "guardada" | "rechazada" | "comprobando"; mensaje?: string };

type Props = {
  apariencia: Apariencia;
  alCambiarApariencia: (a: Apariencia) => void;
  clave: EstadoClave;
  alComprobar: () => void;
  gasto: Gasto;
  alCambiarTope: () => void;
  apps: string[];
  appAudio: string;
  alCambiarApp: (app: string) => void;
  cadaMin: number;
  alCambiarCada: (min: number) => void;
};

export const INTERVALOS = [5, 10, 15, 20];
const NOMBRE_ACENTO = { azul: "Azul", morado: "Morado", amarillo: "Amarillo" } as const;
const claves = <T extends object>(o: T) => Object.keys(o) as (keyof T)[];

export function Configuracion(p: Props) {
  const { apariencia, clave, gasto } = p;
  const conTope = Number.isFinite(gasto.tope);
  const [cambiando, setCambiando] = useState(false);
  const [valor, setValor] = useState("");
  const [tope, setTope] = useState(String(conTope ? gasto.tope : TOPE_USD).replace(".", ","));
  const [aviso, setAviso] = useState<string | null>(null);
  const falta = clave.estado === "falta" || clave.estado === "rechazada";
  const usado = gasto.gastado + gasto.reservado;

  async function guardarClave() {
    p.alComprobar();
    setCambiando(false);
    await enviar({ cmd: "clave", valor });
    setValor("");
  }

  async function cambiarTope() {
    const n = Number(tope.replace(",", "."));
    if (tope.trim() === "" || !Number.isFinite(n) || n < 0) {
      setAviso("Escribí un monto en dólares, por ejemplo 5.");
      return;
    }
    await guardarTope(n);
    setAviso("Tope guardado.");
    p.alCambiarTope();
  }

  return (
    <>
      <div>
        <div className="etiqueta">Configuración</div>
        <h1>Ajustes</h1>
      </div>
      <div className="ajustes">
        <div>
          <section className="tarjeta">
            <h2>Apariencia</h2>
            <div role="group" aria-label="Tema">
              <div className="nombre-campo">Tema</div>
              <div className="segmentos">
                {claves(TEMAS).map((t) => (
                  <button key={t} aria-pressed={apariencia.tema === t} onClick={() => p.alCambiarApariencia({ ...apariencia, tema: t })}>
                    {TEMAS[t]}
                  </button>
                ))}
              </div>
            </div>
            <div role="group" aria-label="Color de acento">
              <div className="nombre-campo">Color de acento</div>
              <div className="acentos">
                {claves(ACENTOS).map((a) => (
                  <button key={a} aria-pressed={apariencia.acento === a} style={{ "--muestra": ACENTOS[a] } as CSSProperties}
                    onClick={() => p.alCambiarApariencia({ ...apariencia, acento: a })}>
                    <span />{NOMBRE_ACENTO[a]}
                  </button>
                ))}
              </div>
            </div>
          </section>

          <section className="tarjeta">
            <h2>Clases y transcripción</h2>
            <label className="renglon">
              <span className="fila-texto">
                <b>Capturar audio de</b>
                <small>Podés elegir otra app al iniciar cada clase</small>
              </span>
              <select className="campo" value={p.appAudio} onChange={(e) => p.alCambiarApp(e.target.value)}>
                {p.apps.map((a) => <option key={a} value={a}>{nombreApp(a)}</option>)}
              </select>
            </label>
            <label className="renglon">
              <span className="fila-texto">
                <b>Preguntas en vivo</b>
                <small>Solo si las activás desde la botonera, en cada clase</small>
              </span>
              <select className="campo" value={p.cadaMin} onChange={(e) => p.alCambiarCada(Number(e.target.value))}>
                {INTERVALOS.map((m) => <option key={m} value={m}>Cada {m} min</option>)}
              </select>
            </label>
          </section>
        </div>

        <section className="tarjeta">
          <div className="titulo-tarjeta">
            <h2>Claude</h2>
            {clave.estado === "guardada" && <span className="chip bien">Clave guardada</span>}
            {clave.estado === "comprobando" && <span className="chip">Comprobando…</span>}
            {falta && <span className="chip mal">Falta la clave</span>}
          </div>
          <div>
            <div className="nombre-campo">Clave de API</div>
            {cambiando || falta ? (
              <form className="en-linea" onSubmit={(e) => { e.preventDefault(); guardarClave(); }}>
                <input className="campo" type="password" autoComplete="off" aria-label="Clave de API" placeholder="sk-ant-…"
                  value={valor} onChange={(e) => setValor(e.target.value)} />
                <button className="secundario" disabled={!valor.trim()}>Guardar</button>
              </form>
            ) : (
              <div className="en-linea">
                <div className="campo">sk-ant-••••••••••••••••</div>
                <button className="secundario" disabled={clave.estado === "comprobando"} onClick={() => setCambiando(true)}>Cambiar</button>
              </div>
            )}
            {clave.estado === "rechazada" && <p className="texto-mal">{clave.mensaje}</p>}
            <p className="ayuda">
              {clave.estado === "falta" && "Se crea en platform.claude.com, en API keys. La cuenta necesita saldo cargado. "}
              Se guarda en el almacén seguro de Windows, nunca en tus datos ni en los backups.
            </p>
          </div>
          <div>
            <div className="titulo-tarjeta">
              <div className="nombre-campo">Gasto de {mesActual()}</div>
              <div className="gasto">{dolares(gasto.gastado)} {conTope && <span>de {dolares(gasto.tope)}</span>}</div>
            </div>
            {conTope && (
              <div className={usado >= gasto.tope ? "medidor lleno" : "medidor"}>
                <div style={{ width: `${gasto.tope > 0 ? Math.min(100, (100 * usado) / gasto.tope) : 100}%` }} />
              </div>
            )}
            {conTope && gasto.reservado > 0 && <p className="ayuda">La barra incluye {dolares(gasto.reservado)} reservados para resúmenes en camino.</p>}
          </div>
          <div>
            <label className="titulo-tarjeta">
              <span className="nombre-campo">Tope por mes, en dólares</span>
              <input type="checkbox" className="interruptor" aria-label="Poner un tope de gasto" checked={conTope}
                onChange={(e) => { setAviso(null); setTope(String(TOPE_USD)); guardarTope(e.target.checked ? TOPE_USD : Infinity).then(p.alCambiarTope); }} />
            </label>
            {conTope && <form className="en-linea" onSubmit={(e) => { e.preventDefault(); cambiarTope(); }}>
              <input className="campo" inputMode="decimal" aria-label="Tope por mes, en dólares" value={tope} onChange={(e) => setTope(e.target.value)} />
              <button className="secundario">Guardar</button>
            </form>}
            <p className="ayuda" role="status">{aviso ?? (conTope ? "Te aviso al 80%. Al llegar al tope se pausa y te pido ampliarlo." : "Sin tope: Focus no frena los resúmenes, las preguntas ni el chat por gasto.")}</p>
          </div>
        </section>
      </div>
    </>
  );
}

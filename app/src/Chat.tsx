// El botón flotante "Preguntar" y su panel (decisión 0010; mockup Tema). Vive afuera de las pantallas: al tocar
// una cita cambia lo que se ve detrás y la conversación sigue abierta.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { aprendidoDe, conversacionDe, type Aprendido, type Cita, type CitaClase, type MensajeChat } from "./base";
import { dia, minuto } from "./formato";
import { IconoAchicar, IconoAgrandar, IconoCerrar, IconoChat, IconoEnviar } from "./Iconos";
import { enviar, escucharMotor } from "./motor";

type Props = {
  materia: string;
  clase: { id: number; numero: number } | null; // la que se está viendo: se puede buscar solo en ella
  numeroDeClase: (id: number) => number;
  hayClave: boolean;
  enClase: boolean; // mientras se graba, la memoria es para Zoom y Whisper
  verCita: (c: Cita) => void;
  iluminar: (cs: CitaClase[]) => void; // las citas que se marcan en la biblioteca, al lado del chat
  alto: boolean; // ocupa todo el alto de la ventana
  cambiarAlto: (alto: boolean) => void;
  abrirConfiguracion: () => void;
  alGastar: () => void;
};

const ESPERAS = { preparando: "Preparando tus clases…", buscando: "Buscando en tu materia…" };

export function Chat(props: Props) {
  const [abierto, setAbierto] = useState<boolean | null>(null); // null: todavía no se abrió
  // al cerrar el panel, el foco del teclado vuelve al botón
  if (!abierto)
    return <button className="preguntar" autoFocus={abierto === false} onClick={() => setAbierto(true)}><IconoChat />Preguntar</button>;
  // con la materia como clave, cambiar de materia empieza de cero
  return <Panel key={props.materia} {...props} cerrar={() => setAbierto(false)} />;
}

function Panel({ materia, clase, numeroDeClase, hayClave, enClase, verCita, iluminar, alto, cambiarAlto, abrirConfiguracion, alGastar, cerrar }: Props & { cerrar: () => void }) {
  const [vista, setVista] = useState<"chat" | "aprendido">("chat");
  const [mensajes, setMensajes] = useState<MensajeChat[]>([]);
  const [aprendido, setAprendido] = useState<Aprendido[]>([]);
  const [texto, setTexto] = useState("");
  const [soloClase, setSoloClase] = useState(false);
  const [espera, setEspera] = useState<string | null>(null); // qué está haciendo; null: no hay una pregunta en camino
  const [parcial, setParcial] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [resumiendo, setResumiendo] = useState<string | null>(null);
  const [apuntada, setApuntada] = useState<Cita | null>(null); // la cita que tiene el mouse o el foco encima
  const enviada = useRef(""); // la última pregunta, por si falla
  const campo = useRef<HTMLTextAreaElement>(null);
  const caja = useRef<HTMLDivElement>(null);
  const alGastarActual = useRef(alGastar);
  alGastarActual.current = alGastar;
  const falla = (e: unknown) => setError(String(e));

  useEffect(() => {
    const leerAprendido = () => aprendidoDe(materia).then(setAprendido).catch(falla);
    conversacionDe(materia).then(setMensajes).catch(falla);
    leerAprendido();
    const escucha = escucharMotor((e) => {
      if ((e.evento !== "chat" && e.evento !== "aprendido") || e.materia !== materia) return;
      if (e.evento === "aprendido") {
        setResumiendo(e.estado === "resumiendo" ? "Guardando lo que aprendiste…"
          : e.estado === "pendiente" ? `Lo aprendido queda pendiente. ${e.mensaje ?? ""}` : null);
        // también se cierra sola si quedó quieta: lo que se ve tiene que coincidir con lo guardado
        conversacionDe(materia).then(setMensajes).catch(falla);
        leerAprendido();
        if (e.estado === "listo") alGastarActual.current();
        return;
      }
      if (e.estado === "escribiendo") {
        setEspera("");
        setParcial((p) => p + e.trozo);
        return;
      }
      if (e.estado === "preparando" || e.estado === "buscando") return setEspera(ESPERAS[e.estado]);
      setEspera(null);
      setParcial("");
      // se lee de la base, por si el panel se cerró y se volvió a abrir mientras Claude contestaba
      conversacionDe(materia).then(setMensajes).catch(falla);
      if (e.estado === "error") {
        setError(e.mensaje);
        setTexto((t) => t || enviada.current); // vuelve al campo, para no tener que escribirla de nuevo
      } else alGastarActual.current();
    });
    return () => { escucha.then((f) => f()); };
  }, [materia]);

  useEffect(() => { campo.current?.focus(); }, [vista]);
  useEffect(() => { caja.current?.scrollTo({ top: caja.current.scrollHeight }); }, [mensajes, parcial, espera, error]);

  // se marca lo que cita la última respuesta; al apuntar a una cita, solo esa
  useEffect(() => {
    const citas = apuntada ? [apuntada] : vista === "chat" ? (mensajes[mensajes.length - 1]?.citas ?? []) : [];
    iluminar(citas.filter((c) => "clase_id" in c));
  }, [apuntada, vista, mensajes]);
  useEffect(() => () => iluminar([]), []);

  function preguntar() {
    const pregunta = texto.trim();
    if (!pregunta || espera !== null) return;
    enviada.current = pregunta;
    setTexto("");
    setError(null);
    setEspera(ESPERAS.buscando);
    setMensajes((ms) => [...ms, { rol: "user", texto: pregunta, citas: [] }]);
    enviar({ cmd: "chat", materia, pregunta, ...(soloClase && clase ? { clase_id: clase.id } : {}) })
      .catch((e) => { setEspera(null); falla(e); });
  }

  function nueva() {
    setMensajes([]);
    setApuntada(null);
    setError(null);
    enviar({ cmd: "chat_nueva", materia }).catch(falla);
    campo.current?.focus();
  }

  const citas = (cs: Cita[]) => cs.length > 0 && (
    <div className="citas">
      {cs.map((c, i) => (
        <button key={i} onClick={() => verCita(c)} onMouseEnter={() => setApuntada(c)} onMouseLeave={() => setApuntada(null)}
          onFocus={() => setApuntada(c)} onBlur={() => setApuntada(null)}>
          {"material_id" in c ? c.titulo : `Clase ${numeroDeClase(c.clase_id)}${c.inicio_s !== null ? ` · min ${minuto(c.inicio_s)}` : ""}`}
        </button>
      ))}
    </div>
  );

  return (
    <section className={alto ? "chat alto" : "chat"} aria-label="Chat de la materia" onKeyDown={(e) => { if (e.key === "Escape") cerrar(); }}>
      <header>
        <div>
          <h2>{materia ? "Preguntale a la materia" : "Preguntales a tus clases"}</h2>
          <p className="ayuda">Responde solo con tus clases y tu material</p>
        </div>
        <div className="botones-chat">
          <button aria-label={alto ? "Achicar chat" : "Agrandar chat"} title={alto ? "Achicar" : "Agrandar"} onClick={() => cambiarAlto(!alto)}>
            {alto ? <IconoAchicar /> : <IconoAgrandar />}
          </button>
          <button aria-label="Cerrar chat" title="Cerrar" onClick={cerrar}><IconoCerrar /></button>
        </div>
      </header>
      <div className="barra-chat">
        <div className="segmentos" role="group" aria-label="Qué ver">
          <button aria-pressed={vista === "chat"} onClick={() => setVista("chat")}>Conversación</button>
          <button aria-pressed={vista === "aprendido"} onClick={() => setVista("aprendido")}>Lo aprendido</button>
        </div>
        {vista === "chat" && mensajes.length > 0 && (
          <button className="pastilla" disabled={espera !== null} onClick={nueva} title="Guarda lo que aprendiste y borra esta conversación">Nueva</button>
        )}
      </div>

      {vista === "aprendido" ? (
        <div className="charla" tabIndex={0} aria-label="Lo aprendido">
          {resumiendo && <p className="ayuda" role="status">{resumiendo}</p>}
          {aprendido.length === 0 && !resumiendo && (
            <p className="ayuda">Cuando termines una conversación, acá queda un resumen de lo que aprendiste.</p>
          )}
          {aprendido.map((a) => (
            <article key={a.id}>
              <small>{dia(a.fecha)}</small>
              <h3>{a.titulo}</h3>
              <ul>{a.puntos.map((p, i) => <li key={i}>{p.texto}{p.cita && citas([p.cita])}</li>)}</ul>
            </article>
          ))}
        </div>
      ) : (
        <>
          <div className="charla" ref={caja} tabIndex={0} aria-label="Conversación">
            {mensajes.length === 0 && (
              <p className="ayuda">
                Preguntá lo que no te quedó claro. Cada respuesta te lleva al minuto o al archivo de donde salió.
                <br /><br />
                Al tocar “Nueva”, o si pasan 30 minutos, se guarda lo que aprendiste y se borra la conversación.
              </p>
            )}
            {mensajes.map((m, i) => m.rol === "user"
              ? <p key={i} className="pregunta-chat">{m.texto}</p>
              : <div key={i} className="respuesta-chat"><Texto>{m.texto}</Texto>{citas(m.citas)}</div>)}
            {parcial && <div className="respuesta-chat"><Texto>{parcial}</Texto></div>}
            <div role="status">
              {espera && <p className="ayuda">{espera}</p>}
              {resumiendo && <p className="ayuda">{resumiendo}</p>}
            </div>
            {error && <p className="texto-mal" role="alert">{error}</p>}
          </div>
          <footer>
            {!hayClave ? (
              <p className="ayuda">Falta la clave de Claude. <button className="enlace" onClick={abrirConfiguracion}>Cargarla en Configuración</button></p>
            ) : enClase ? (
              <p className="ayuda">El chat vuelve cuando termine la clase en curso.</p>
            ) : (
              <>
                {clase && (
                  <label className="solo-clase">
                    <input type="checkbox" className="interruptor" checked={soloClase} onChange={(e) => setSoloClase(e.target.checked)} />
                    Solo esta clase (Clase {clase.numero})
                  </label>
                )}
                <div className="escribir">
                  <textarea ref={campo} rows={1} aria-label="Pregunta" maxLength={1000} value={texto}
                    placeholder={soloClase && clase ? "Preguntá sobre esta clase…" : "Preguntá sobre esta materia…"}
                    onChange={(e) => setTexto(e.target.value)}
                    onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); preguntar(); } }} />
                  <button aria-label="Enviar" disabled={!texto.trim() || espera !== null} onClick={preguntar}><IconoEnviar /></button>
                </div>
              </>
            )}
          </footer>
        </>
      )}
    </section>
  );
}

/** Lo único de Markdown que Claude puede usar acá: **negrita** y listas con guiones o números. */
function Texto({ children }: { children: string }) {
  const negritas = (t: string) => t.split(/\*\*(.+?)\*\*/g).map((p, i) => (i % 2 ? <b key={i}>{p}</b> : p));
  const partes: ReactNode[] = [];
  let lista: ReactNode[] = [];
  const cerrarLista = () => { if (lista.length) partes.push(<ul key={partes.length}>{lista}</ul>); lista = []; };
  for (const linea of children.split("\n")) {
    const punto = linea.match(/^\s*(?:[-*•]|(\d+)[.)])\s+(.*)/);
    if (punto) lista.push(<li key={lista.length} className={punto[1] ? "numerada" : undefined}>{punto[1] && `${punto[1]}. `}{negritas(punto[2])}</li>);
    else {
      cerrarLista();
      if (linea.trim()) partes.push(<p key={partes.length}>{negritas(linea)}</p>);
    }
  }
  cerrarLista();
  return <>{partes}</>;
}

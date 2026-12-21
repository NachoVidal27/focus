// Ventana principal del esqueleto: iniciar una clase, ver el texto en vivo, terminarla y
// revisar las clases guardadas. Es un primer paso: el diseño completo (panel, botonera, biblioteca)
// viene después, sobre esta misma base.
import { useEffect, useRef, useState } from "react";
import {
  borrarClase, crearClase, gastoDelMes, listarClases, resumenDe, segmentos, terminarClase,
  type Clase, type Gasto, type Resumen, type Segmento, type Tema,
} from "./base";
import { Configuracion, type EstadoClave } from "./Configuracion";
import { dolares, fecha, minuto } from "./formato";
import { enviar, escucharMotor, type AppConAudio, type EventoMotor } from "./motor";
import { VistaResumen } from "./Resumen";

type Fase = "inicio" | "cargando" | "grabando" | "procesando";
type Abierta = { clase: Clase; segmentos: Segmento[]; resumen: Resumen | null; temas: Tema[] };
type Linea = { inicio_s: number; texto: string };

const ZOOM = "Zoom.exe";

const ETIQUETA_ESTADO: Record<string, string> = {
  grabando: "grabando",
  procesando: "procesando",
  lista: "lista",
  error: "con error",
};

export default function App() {
  const [fase, setFase] = useState<Fase>("inicio");
  const [claseActual, setClaseActual] = useState<number | null>(null);
  const [lineas, setLineas] = useState<Linea[]>([]);
  const [silencio, setSilencio] = useState(false);
  const [progreso, setProgreso] = useState(0);
  const [apps, setApps] = useState<AppConAudio[]>([]);
  const [appElegida, setAppElegida] = useState(ZOOM);
  const [materia, setMateria] = useState("");
  const [clases, setClases] = useState<Clase[]>([]);
  const [abierta, setAbierta] = useState<Abierta | null>(null);
  const [solapa, setSolapa] = useState<"resumen" | "transcripcion">("resumen");
  const [clave, setClave] = useState<EstadoClave>({ estado: "falta" });
  const [gasto, setGasto] = useState<Gasto | null>(null);
  const [configurando, setConfigurando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // los eventos llegan en una función registrada una sola vez: leemos la clase actual desde una ref
  const actual = useRef<number | null>(null);
  actual.current = claseActual;
  const finDelTexto = useRef<HTMLDivElement>(null);

  const claseAbierta = useRef<number | null>(null);
  claseAbierta.current = abierta?.clase.id ?? null;

  const refrescarGasto = () => gastoDelMes().then(setGasto).catch((e) => setError(String(e)));
  const refrescarClases = () => listarClases().then(setClases).catch((e) => setError(String(e)));

  useEffect(() => {
    const alRecibir = (e: EventoMotor) => {
      switch (e.evento) {
        case "apps": {
          // una app puede aparecer más de una vez (por ejemplo, dos programas que usan msedgewebview2):
          // dejamos una entrada por nombre, que es lo que se le pasa al motor
          const porNombre = new Map<string, AppConAudio>();
          for (const a of e.apps) {
            const previa = porNombre.get(a.nombre.toLowerCase());
            porNombre.set(a.nombre.toLowerCase(), { ...a, sonando: a.sonando || !!previa?.sonando });
          }
          setApps([...porNombre.values()]);
          break;
        }
        case "estado":
          if (e.estado === "cargando" || e.estado === "grabando") setFase(e.estado);
          if (e.estado === "procesando") {
            setFase("procesando");
            setProgreso(0);
          }
          if (e.estado === "lista") {
            setFase("inicio");
            setClaseActual(null);
            refrescarClases().then(() => abrir(e.clase_id));
          } else refrescarClases();
          break;
        case "texto":
          setLineas((ls) => [...ls, { inicio_s: e.inicio_s, texto: e.texto }]);
          break;
        case "aviso":
          setSilencio(e.activo);
          break;
        case "progreso":
          // también llega al retomar una clase que quedó a medias, aunque nos perdimos su "procesando"
          setFase("procesando");
          setProgreso(e.porcentaje);
          break;
        case "resumen":
          refrescarGasto();
          if (e.clase_id === claseAbierta.current) abrir(e.clase_id);
          break;
        case "clave":
          setClave({ estado: e.estado, mensaje: e.mensaje });
          break;
        case "error":
          setError(e.mensaje);
          // si la clase ni siquiera arrancó (por ejemplo, la app no estaba abierta), no la guardamos
          if (e.clase_id !== undefined && e.clase_id === actual.current) {
            borrarClase(e.clase_id).then(refrescarClases);
            setClaseActual(null);
            setFase("inicio");
          }
          break;
        case "motor_cerrado":
          setError("El motor de transcripción se cerró. Reiniciá Focus.");
          break;
      }
    };
    const dejarDeEscuchar = escucharMotor(alRecibir);
    enviar({ cmd: "apps" }).catch((e) => setError(String(e)));
    enviar({ cmd: "clave" }).catch(() => {}); // si falla, ya lo avisó la línea anterior
    refrescarClases();
    refrescarGasto();
    return () => {
      dejarDeEscuchar.then((f) => f());
    };
  }, []);

  // ojo: scrollIntoView devuelve una promesa en WebView2 reciente; un efecto de React solo puede
  // devolver una función de limpieza, así que lo llamamos dentro de llaves para no devolver nada
  useEffect(() => {
    finDelTexto.current?.scrollIntoView({ behavior: "smooth" });
  }, [lineas]);

  async function iniciar() {
    setError(null);
    setLineas([]);
    setSilencio(false);
    setAbierta(null);
    try {
      const id = await crearClase(materia.trim(), appElegida);
      setClaseActual(id);
      setFase("cargando");
      await enviar({ cmd: "iniciar", clase_id: id, app: appElegida });
    } catch (e) {
      setError(String(e));
      setFase("inicio");
    }
  }

  async function terminar() {
    if (claseActual === null) return;
    await terminarClase(claseActual);
    await enviar({ cmd: "terminar" });
  }

  async function abrir(id: number) {
    const clase = (await listarClases()).find((c) => c.id === id);
    if (clase) setAbierta({ clase, segmentos: await segmentos(id), ...(await resumenDe(id)) });
  }

  const opcionesApps = [
    ...(apps.some((a) => a.nombre.toLowerCase() === ZOOM.toLowerCase()) ? [] : [{ pid: 0, nombre: ZOOM, sonando: false }]),
    ...apps,
  ];

  return (
    <div className="marco">
      <aside className="lateral">
        <h1>Focus</h1>
        <h2>Clases</h2>
        {clases.length === 0 && <p className="tenue">Todavía no hay clases.</p>}
        <ul className="clases">
          {clases.map((c) => (
            <li key={c.id}>
              <button className={abierta?.clase.id === c.id ? "clase elegida" : "clase"} onClick={() => { setConfigurando(false); abrir(c.id); }}>
                <span className="clase-nombre">{c.materia || "Sin materia"}</span>
                <span className="tenue">
                  {fecha(c.inicio)} · {c.duracion_s ? minuto(c.duracion_s) : "—"}
                </span>
                {c.estado && c.estado !== "lista" && <span className={`etiqueta ${c.estado}`}>{ETIQUETA_ESTADO[c.estado]}</span>}
              </button>
            </li>
          ))}
        </ul>
        <button className="secundario ajustes" onClick={() => setConfigurando(true)}>Configuración</button>
      </aside>

      <main className="principal">
        {error && (
          <div className="error" role="alert">
            {error}
            <button className="cerrar" onClick={() => setError(null)} aria-label="Cerrar aviso">×</button>
          </div>
        )}

        {gasto && gasto.gastado + gasto.reservado >= gasto.tope * 0.8 && (
          <div className="aviso">
            Ya usaste {dolares(gasto.gastado + gasto.reservado)} de los {dolares(gasto.tope)} de Claude de este mes. Al llegar al
            tope, los resúmenes se frenan hasta que lo amplíes en Configuración.
          </div>
        )}

        {configurando && gasto && (
          <Configuracion
            clave={clave}
            gasto={gasto}
            alComprobar={() => setClave({ estado: "comprobando" })}
            alCambiarTope={refrescarGasto}
            cerrar={() => setConfigurando(false)}
          />
        )}

        {!configurando && fase === "inicio" && !abierta && (
          <section className="tarjeta">
            <h2>Nueva clase</h2>
            <label>
              Materia
              <input value={materia} onChange={(e) => setMateria(e.target.value)} placeholder="Ej.: Gestión de proyectos" />
            </label>
            <label>
              Escuchar la app
              <div className="fila">
                <select value={appElegida} onChange={(e) => setAppElegida(e.target.value)}>
                  {opcionesApps.map((a) => (
                    <option key={a.nombre} value={a.nombre}>
                      {a.nombre.replace(/\.exe$/i, "")}
                      {a.sonando ? " · sonando" : ""}
                    </option>
                  ))}
                </select>
                <button className="secundario" onClick={() => enviar({ cmd: "apps" })}>Actualizar</button>
              </div>
            </label>
            <button className="primario" onClick={iniciar}>Iniciar clase</button>
          </section>
        )}

        {!configurando && fase === "inicio" && abierta && (
          <section className="transcripcion">
            <header className="encabezado">
              <div>
                <h2>{abierta.clase.materia || "Sin materia"}</h2>
                <p className="tenue">
                  {fecha(abierta.clase.inicio)} · {abierta.clase.app.replace(/\.exe$/i, "")} ·{" "}
                  {abierta.segmentos[0]?.pasada === "final" ? "transcripción final" : "transcripción en vivo (todavía sin la final)"}
                </p>
              </div>
              <button className="secundario" onClick={() => setAbierta(null)}>Nueva clase</button>
            </header>
            <nav className="solapas">
              <button className={solapa === "resumen" ? "elegida" : ""} onClick={() => setSolapa("resumen")}>Resumen</button>
              <button className={solapa === "transcripcion" ? "elegida" : ""} onClick={() => setSolapa("transcripcion")}>
                Transcripción
              </button>
            </nav>
            {solapa === "resumen" ? (
              <VistaResumen
                resumen={abierta.resumen}
                temas={abierta.temas}
                hayClave={clave.estado === "guardada"}
                pedir={(express) => enviar({ cmd: "resumir", clase_id: abierta.clase.id, express }).catch((e) => setError(String(e)))}
                abrirConfiguracion={() => setConfigurando(true)}
              />
            ) : (
              <Lineas lineas={abierta.segmentos} />
            )}
          </section>
        )}

        {!configurando && (fase === "cargando" || fase === "grabando") && (
          <section className="transcripcion">
            <header className="encabezado">
              <div>
                <h2>{materia || "Clase en curso"}</h2>
                <p className="tenue">
                  {fase === "cargando" ? "Preparando la transcripción…" : `Escuchando ${appElegida.replace(/\.exe$/i, "")}`}
                </p>
              </div>
              <button className="primario" onClick={terminar} disabled={fase !== "grabando"}>Terminar clase</button>
            </header>
            {silencio && (
              <div className="aviso">
                Hace 15 segundos que {appElegida.replace(/\.exe$/i, "")} no suena. ¿Estás en la llamada y con el volumen subido?
              </div>
            )}
            <Lineas lineas={lineas} />
            <div ref={finDelTexto} />
          </section>
        )}

        {!configurando && fase === "procesando" && (
          <section className="tarjeta">
            <h2>Preparando la transcripción final</h2>
            <p className="tenue">
              El modelo grande vuelve a escuchar la clase completa para que el texto quede más preciso. Podés seguir usando la
              computadora.
            </p>
            <div className="barra" aria-label={`Progreso ${progreso}%`}>
              <div style={{ width: `${progreso}%` }} />
            </div>
            <p className="tenue">{progreso}%</p>
          </section>
        )}
      </main>
    </div>
  );
}

function Lineas({ lineas }: { lineas: Linea[] }) {
  if (lineas.length === 0) return <p className="tenue">Todavía no hay texto.</p>;
  return (
    <ol className="lineas">
      {lineas.map((l, i) => (
        <li key={i}>
          <span className="minuto">{minuto(l.inicio_s)}</span>
          <span>{l.texto}</span>
        </li>
      ))}
    </ol>
  );
}

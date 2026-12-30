// El wizard del primer uso (mockup "Focus: wizard de instalación y primer uso"): bienvenida, clave de Claude, tope de gasto,
// materias, prueba de audio y resumen. Mientras se completa, los modelos se bajan de fondo.
// En qué paso quedó se guarda en el ajuste "primer_uso": si se cierra Focus a la mitad, sigue desde ahí.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { DescargaModelos, tieneModelo } from "./Modelos";
import {
  borrarMateria, crearHorario, crearMateria, guardarTope, IDIOMAS, listarMaterias, MAX_MATERIAS, TOPE_USD, type Gasto, type Horario, type Idioma, type Materia,
} from "./base";
import { CampoHora } from "./Campos";
import type { EstadoClave } from "./Configuracion";
import { DIAS, DIAS_CORTOS } from "./fechas";
import { dolares, nombreApp, plural } from "./formato";
import { IconoCerrar, IconoListo } from "./Iconos";
import { opcionesDeApp } from "./IniciarClase";
import { semestreDe } from "./Materias";
import { enviar, type AppConAudio, type EventoMotor, type OrdenMotor } from "./motor";

export type EstadoPc = Extract<EventoMotor, { evento: "pc" }>;
export type EstadoModelos = Extract<EventoMotor, { evento: "modelos" }>;
export type EstadoPrueba = Extract<EventoMotor, { evento: "prueba" }>;

type Props = {
  paso: number;
  irA: (paso: number) => void;
  terminar: () => void;
  aviso: string | null; // un error que no es de ningún paso (por ejemplo, el motor se cerró)
  pc: EstadoPc | null;
  modelos: EstadoModelos | null;
  clave: EstadoClave;
  alComprobar: () => void;
  gasto: Gasto | null;
  alCambiarTope: () => void;
  materias: Materia[];
  horarios: Horario[];
  semestre: string | undefined;
  cambiaronMaterias: () => void;
  apps: AppConAudio[];
  prueba: EstadoPrueba | null;
  conWindows: boolean | null;
  alCambiarWindows: (si: boolean) => void;
  error: (e: unknown) => void;
};

const ULTIMO = 5;
const TOPES = [3, 5, 10];
const gb = (bytes: number) => (bytes / 1e9).toFixed(bytes < 10e9 ? 1 : 0).replace(".0", "").replace(".", ",");
const probando = (p: EstadoPrueba | null) => p !== null && p.estado !== "lista" && p.estado !== "error";

export function PrimerUso(p: Props) {
  const { paso, irA } = p;
  const [valor, setValor] = useState("");
  const titulo = useRef<HTMLHeadingElement>(null);
  const mandar = (orden: OrdenMotor) => enviar(orden).catch(p.error);
  const conClave = p.clave.estado === "guardada";
  const comprobando = p.clave.estado === "comprobando";
  const tope = p.gasto?.tope ?? TOPE_USD;
  const conTope = tope !== Infinity;
  const ponerTope = (usd: number) => guardarTope(usd).then(p.alCambiarTope).catch(p.error);
  const escuchado = p.prueba?.estado === "lista";

  useEffect(() => {
    mandar({ cmd: "pc" });
    if (paso > 0) mandar({ cmd: "modelos", accion: "bajar" }); // quedó a la mitad: la descarga sigue
  }, []);

  // al cambiar de paso, el foco va al título: así el lector de pantalla lo lee y Tab sigue desde ahí
  useEffect(() => { titulo.current?.focus(); }, [paso]);

  function comprobar() {
    p.alComprobar();
    mandar({ cmd: "clave", valor: valor.trim() });
    setValor("");
  }

  function seguir() {
    if (paso === 0) mandar({ cmd: "modelos", accion: "bajar" });
    if (paso === ULTIMO) p.terminar();
    else irA(paso + 1);
  }

  const saltar = paso === 1 && !conClave ? "Cargarla después" : paso === 4 && !escuchado ? "Probar después" : null;
  const cabeza = (n: number, texto: string) => (
    <div>
      <div className="etiqueta">Paso {n} de 4</div>
      <h1 ref={titulo} tabIndex={-1}>{texto}</h1>
    </div>
  );

  return (
    <main className="primer-uso">
      <div className="tarjeta asistente">
        <div className="puntos-paso" role="img" aria-label={`Pantalla ${paso + 1} de ${ULTIMO + 1}`}>
          {Array.from({ length: ULTIMO + 1 }, (_, i) => <i key={i} className={i === paso ? "ahora" : i < paso ? "hecho" : ""} />)}
        </div>
        {p.aviso && <div className="aviso mal" role="alert">{p.aviso}</div>}

        <div className="paso-asistente" key={paso}>
          {paso === 0 && (
            <>
              <h1 className="grande" ref={titulo} tabIndex={-1}>Tu copiloto de cursada</h1>
              <p>Transcribe tus clases en tu PC, arma resúmenes por tema, te pregunta para que repases y te avisa antes de cada entrega.</p>
              <TuPc pc={p.pc} />
              <p className="ayuda">Al empezar se descargan los modelos que transcriben: 1,2 GB, una sola vez. Mientras tanto configurás el resto.</p>
            </>
          )}

          {paso === 1 && (
            <>
              {cabeza(1, "Conectá tu cuenta de Claude")}
              <p>Los resúmenes, las preguntas y el chat los hace Claude con tu propia clave. A Claude va solo texto: el audio nunca sale de tu PC.</p>
              {conClave ? (
                <Bien>La clave funciona y quedó guardada</Bien>
              ) : (
                <form id="form-clave" onSubmit={(e) => { e.preventDefault(); if (valor.trim()) comprobar(); }}>
                  <label className="nombre-campo">Clave de API
                    <input className="campo" type="password" autoComplete="off" placeholder="sk-ant-…" disabled={comprobando}
                      value={valor} onChange={(e) => setValor(e.target.value)} />
                  </label>
                </form>
              )}
              {p.clave.estado === "rechazada" && (
                <Falla titulo="No pude guardar la clave" texto={(p.clave.mensaje ?? "").replace("Revisala en Configuración.", "Fijate que esté completa y que no la hayas borrado en la consola.")} />
              )}
              {!conClave && (
                <div className="hundido">
                  <b>¿No tenés una clave?</b>
                  <p className="ayuda">Se crea en la consola de Claude y necesita saldo cargado. La suscripción Pro o Max no sirve para esto.</p>
                  <button className="enlace" onClick={() => mandar({ cmd: "consola" })}>Abrir platform.claude.com</button>
                </div>
              )}
              <p className="ayuda">Se guarda en el almacén seguro de Windows, nunca en tus datos ni en los backups.</p>
            </>
          )}

          {paso === 2 && (
            <>
              {cabeza(2, "¿Querés poner un tope de gasto?")}
              <p>Claude te cobra lo que usás. Con un tope, Focus te avisa al 80% y al llegar pausa los resúmenes, las preguntas y el chat hasta que lo amplíes.</p>
              <div className="opciones-grandes dos" role="group" aria-label="Tope de gasto">
                <button aria-pressed={conTope} onClick={() => !conTope && ponerTope(TOPE_USD)}>Sí, poner un tope</button>
                <button aria-pressed={!conTope} onClick={() => ponerTope(Infinity)}>No, sin tope</button>
              </div>
              {conTope && (
                <>
                  <div className="nombre-campo">¿Cuánto por mes?</div>
                  <div className="opciones-grandes" role="group" aria-label="Tope por mes, en dólares">
                    {TOPES.map((t) => <button key={t} aria-pressed={tope === t} onClick={() => ponerTope(t)}>US$ {t}</button>)}
                  </div>
                </>
              )}
              <p className="ayuda">Podés cambiarlo cuando quieras en Configuración{conTope && ", también por otro monto"}.</p>
            </>
          )}

          {paso === 3 && (
            <>
              {cabeza(3, "Tus materias")}
              <p>Con el día y la hora, Focus te avisa 10 minutos antes de cada clase.</p>
              <TusMaterias materias={p.materias} horarios={p.horarios} semestre={p.semestre} cambio={p.cambiaronMaterias} error={p.error} />
              <p className="ayuda">Hasta {MAX_MATERIAS}. Las fechas del semestre, el glosario y el material del docente se cargan después.</p>
            </>
          )}

          {paso === 4 && (
            <>
              {cabeza(4, "Probemos el audio")}
              <p>Poné a sonar un video en la app que elijas. Focus escucha 10 segundos y te muestra lo que entendió.</p>
              <ProbarAudio apps={p.apps} prueba={p.prueba} listo={tieneModelo(p.modelos, "chico")} mandar={mandar} />
              <p className="ayuda">Esta prueba no se guarda ni gasta saldo de Claude.</p>
            </>
          )}

          {paso === ULTIMO && (
            <>
              <h1 className="grande" ref={titulo} tabIndex={-1}>Todo listo</h1>
              <div className="hundido">
                <Dato bien={conClave} nombre="Claude">
                  {!conClave ? "Falta la clave: sin resúmenes ni chat" : conTope ? `Hasta ${dolares(tope)} por mes` : "Sin tope de gasto"}
                </Dato>
                <Dato bien={p.materias.length > 0} nombre="Materias">{resumenMaterias(p.materias, p.horarios)}</Dato>
                <Dato bien={escuchado} nombre="Audio">{escuchado ? `${nombreApp(p.prueba!.app)} se escucha bien` : "Sin probar"}</Dato>
              </div>
              <label className="renglon-asistente">
                <span className="fila-texto">
                  <b>Arrancar Focus con Windows</b>
                  <small>Queda al lado del reloj para avisarte de clases y entregas</small>
                </span>
                <input type="checkbox" className="interruptor" checked={!!p.conWindows} disabled={p.conWindows === null}
                  onChange={(e) => p.alCambiarWindows(e.target.checked)} />
              </label>
              <p><b>Antes de tu primera clase:</b> avisá que vas a transcribirla y respetá las reglas de tu universidad.</p>
              <p className="ayuda">Telegram es opcional. Lo conectás cuando quieras en Configuración.</p>
            </>
          )}
        </div>

        {paso > 0 && <DescargaModelos modelos={p.modelos} alReintentar={() => mandar({ cmd: "modelos", accion: "bajar" })} />}

        <div className="pie">
          {paso > 0 && <button className="secundario atras" onClick={() => irA(paso - 1)}>Atrás</button>}
          {saltar && <button className="secundario" onClick={() => irA(paso + 1)}>{saltar}</button>}
          {paso === 1 && !conClave ? (
            <button className="primario" form="form-clave" disabled={!valor.trim() || comprobando}>{comprobando ? "Comprobando…" : "Comprobar"}</button>
          ) : !(paso === 4 && !escuchado) && (
            <button className="primario" onClick={seguir}>{paso === 0 ? "Empezar" : paso === ULTIMO ? "Ir al panel" : "Siguiente"}</button>
          )}
        </div>
      </div>
    </main>
  );
}

function resumenMaterias(materias: Materia[], horarios: Horario[]) {
  if (materias.length === 0) return "Sin cargar";
  const con = materias.filter((m) => horarios.some((h) => h.materia_id === m.id)).length;
  return con === materias.length ? `${con} con horario` : `${plural(materias.length, "materia", "materias")}, ${con} con horario`;
}

const Bien = ({ children }: { children: ReactNode }) => <div className="completo" role="status"><IconoListo /><b>{children}</b></div>;

function Falla({ titulo, texto, children }: { titulo: string; texto: string; children?: ReactNode }) {
  const caja = useRef<HTMLDivElement>(null);
  useEffect(() => { caja.current?.scrollIntoView({ block: "nearest" }); }, []); // con la ventana chica puede aparecer más abajo
  return (
    <div className="falla" role="alert" ref={caja}>
      <b>{titulo}</b>
      <p>{texto}</p>
      {children && <div className="botones">{children}</div>}
    </div>
  );
}

function Dato({ bien, nombre, children }: { bien: boolean; nombre: string; children: ReactNode }) {
  return (
    <div className={bien ? "dato bien" : "dato"}>
      {bien ? <IconoListo /> : <i aria-hidden="true">!</i>}<b>{nombre}</b><span>{children}</span>
    </div>
  );
}

function TuPc({ pc }: { pc: EstadoPc | null }) {
  const lugar = pc !== null && pc.libre >= pc.necesita;
  return (
    <>
      <div className="hundido">
        <div className="etiqueta">Tu PC</div>
        {pc === null ? <p className="ayuda" role="status">Revisando…</p> : (
          <>
            <Dato bien nombre={pc.windows}>Compatible</Dato>
            <Dato bien={pc.graficos !== null} nombre={pc.graficos ?? "Sin gráficos Intel"}>
              {pc.graficos ? "Acelera la transcripción" : "Transcribe con el procesador"}
            </Dato>
            <Dato bien={lugar} nombre={`${gb(pc.libre)} GB libres`}>{pc.necesita > 0 ? `Hacen falta ${gb(pc.necesita)} GB` : "Los modelos ya están"}</Dato>
          </>
        )}
      </div>
      {pc !== null && pc.graficos === null && (
        <p className="ayuda">Sin gráficos Intel, Focus puede usar cerca de la mitad del procesador durante la clase y trabar Zoom. Probalo antes de una clase importante.</p>
      )}
      {pc !== null && !lugar && (
        <Falla titulo="Falta espacio en el disco" texto={`Los modelos necesitan ${gb(pc.necesita)} GB libres y quedan ${gb(pc.libre)}. Liberá espacio y volvé a probar.`}>
          <button className="secundario" onClick={() => enviar({ cmd: "pc" }).catch(() => {})}>Volver a probar</button>
        </Falla>
      )}
    </>
  );
}

type MateriasProps = { materias: Materia[]; horarios: Horario[]; semestre: string | undefined; cambio: () => void; error: (e: unknown) => void };

function TusMaterias({ materias, horarios, semestre, cambio, error }: MateriasProps) {
  const [abierto, setAbierto] = useState<Materia | "nueva" | null>(null); // a cuál se le agrega un día
  const [nombre, setNombre] = useState("");
  const [idioma, setIdioma] = useState<Idioma>("es");
  const [dia, setDia] = useState(0); // 0: sin horario
  const [inicio, setInicio] = useState("19:00");
  const [fin, setFin] = useState("22:00");
  const nueva = abierto === "nueva";
  const repetida = nueva && materias.some((m) => m.nombre.toLowerCase() === nombre.trim().toLowerCase());
  const falta = (nueva && (!nombre.trim() || repetida)) || (!nueva && dia === 0) || (dia > 0 && !(inicio && inicio < fin));

  function abrir(cual: Materia | "nueva") {
    setAbierto(cual);
    setNombre("");
    setIdioma("es");
    setDia(cual === "nueva" ? 0 : 1);
  }

  async function guardar() {
    try {
      let materia = abierto as Materia;
      if (nueva) {
        await crearMateria(nombre.trim(), idioma);
        materia = (await listarMaterias()).find((m) => m.nombre === nombre.trim())!;
      }
      if (dia > 0) await crearHorario({ materia_id: materia.id, dia, inicio, fin, ...semestreDe(semestre) });
      setAbierto(null);
    } catch (e) {
      error(e);
    }
    cambio();
  }

  return (
    <>
      {materias.map((m) => (
        <div key={m.id} className="renglon-asistente">
          <i className="cuadrado" style={{ background: m.color }} />
          <span className="fila-texto">
            <b>{m.nombre}</b>
            <small>{[IDIOMAS[m.idioma], ...horarios.filter((h) => h.materia_id === m.id).map((h) => `${DIAS_CORTOS[h.dia - 1]} ${h.inicio} a ${h.fin}`)].join(" · ")}</small>
          </span>
          <button className="pastilla" onClick={() => abrir(m)}>+ Día</button>
          <button className="quitar" aria-label={`Quitar ${m.nombre}`} onClick={() => { setAbierto(null); borrarMateria(m.id).then(cambio).catch(error); }}><IconoCerrar /></button>
        </div>
      ))}
      {abierto !== null ? (
        <form className="hundido nueva-materia" onSubmit={(e) => { e.preventDefault(); if (!falta) guardar(); }}>
          {nueva ? (
            <div className="en-linea">
              <input className="campo" autoFocus aria-label="Nombre de la materia" placeholder="Nombre de la materia" value={nombre} onChange={(e) => setNombre(e.target.value)} />
              <select className="campo idioma" aria-label="Idioma en que se dicta" value={idioma} onChange={(e) => setIdioma(e.target.value as Idioma)}>
                {(Object.keys(IDIOMAS) as Idioma[]).map((i) => <option key={i} value={i}>{IDIOMAS[i]}</option>)}
              </select>
            </div>
          ) : <b>Otro día de {abierto.nombre}</b>}
          <div className="en-linea horario-nuevo">
            <select className="campo" aria-label="Día" value={dia} onChange={(e) => setDia(Number(e.target.value))}>
              {nueva && <option value={0}>Sin horario</option>}
              {DIAS.map((d, i) => <option key={d} value={i + 1}>{d}</option>)}
            </select>
            {dia > 0 && (
              <>
                <span className="ayuda">de</span><CampoHora etiqueta="Empieza" valor={inicio} alCambiar={setInicio} />
                <span className="ayuda">a</span><CampoHora etiqueta="Termina" valor={fin} alCambiar={setFin} />
              </>
            )}
          </div>
          {repetida && <p className="texto-mal">Ya cargaste esa materia.</p>}
          <div className="botones">
            <button className="secundario chico" disabled={falta}>Guardar</button>
            <button type="button" className="secundario chico" onClick={() => setAbierto(null)}>Cancelar</button>
          </div>
        </form>
      ) : materias.length < MAX_MATERIAS && (
        <button className="secundario agregar" onClick={() => abrir("nueva")}>+ Agregar materia</button>
      )}
    </>
  );
}

const FALLAS: Record<string, (app: string) => [string, string]> = {
  sin_app: (app) => [`${app} no está abierta`, "Abrila, poné a sonar un video y probá de nuevo."],
  sin_audio: (app) => [`No se escucha nada en ${app}`, `Revisá que el video esté sonando y que ${app} no esté en silencio en Windows.`],
};

function ProbarAudio({ apps, prueba, listo, mandar }: { apps: AppConAudio[]; prueba: EstadoPrueba | null; listo: boolean; mandar: (o: OrdenMotor) => void }) {
  const [elegida, setElegida] = useState(prueba?.app ?? apps.find((a) => a.sonando)?.nombre ?? "chrome.exe");
  const en = nombreApp(elegida);
  const ocupado = probando(prueba);
  const de = prueba?.app === elegida ? prueba : null; // lo que se probó en otra app no cuenta para esta
  const sonando = apps.some((a) => a.sonando && a.nombre.toLowerCase() === elegida.toLowerCase());

  useEffect(() => {
    const preguntar = () => mandar({ cmd: "apps" });
    preguntar();
    const reloj = setInterval(preguntar, 3000);
    return () => clearInterval(reloj);
  }, []);

  // con muchas apps la lista empuja el resultado fuera de la vista
  const resultado = useRef<HTMLDivElement>(null);
  useEffect(() => { if (de) resultado.current?.scrollIntoView({ block: "nearest", behavior: "smooth" }); }, [de?.estado]);

  const probar = (texto: string) => (
    <button className="secundario" disabled={!listo} onClick={() => mandar({ cmd: "probar_audio", app: elegida })}>{texto}</button>
  );

  return (
    <>
      <div className="opciones-grandes" role="group" aria-label="De qué app sale el audio">
        {opcionesDeApp(apps, elegida).map((a) => (
          <button key={a} aria-pressed={a === elegida} disabled={ocupado} onClick={() => setElegida(a)}>{nombreApp(a)}</button>
        ))}
      </div>
      <div ref={resultado}>
        {de?.estado === "error" ? (() => {
          const [titulo, texto] = FALLAS[de.codigo]?.(en) ?? ["No pude hacer la prueba", de.mensaje];
          return <Falla titulo={titulo} texto={texto}>{probar("Probar de nuevo")}</Falla>;
        })() : de?.estado === "lista" ? (
          <div className="hundido" role="status">
            <Dato bien nombre={de.texto ? "Se escucha y se transcribe bien" : `Se escucha ${en}`}>{null}</Dato>
            <p>{de.texto ? `“${de.texto}”` : "No encontré a nadie hablando. Con un video donde se hable vas a ver el texto."}</p>
            <div className="botones">{probar("Probar de nuevo")}</div>
          </div>
        ) : de ? (
          <div className="hundido" role="status">
            <b>{de.estado === "preparando" ? "Preparando la prueba…" : de.estado === "escuchando" ? `Escuchando ${en}…` : "Transcribiendo…"}</b>
            <div className={`medidor prueba ${de.estado}`}><div /></div>
          </div>
        ) : (
          <div className="hundido probar">
            <b>{!listo ? "Falta que se baje el primer modelo" : sonando ? `Se escucha ${en}` : `${en} todavía no suena`}</b>
            {probar("Probar 10 segundos")}
          </div>
        )}
      </div>
    </>
  );
}

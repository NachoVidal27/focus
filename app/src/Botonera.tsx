// La píldora flotante de la clase (H8 a H12): marcar, pausar, activar preguntas y volver a Focus, siempre encima de Zoom.
import { cursorPosition, getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { escucharEstado, mandarAccion, mandarPosicion, type AccionBotonera, type EstadoBotonera } from "./canalBotonera";
import { minuto } from "./formato";
import { IconoAbrir, IconoImportante, IconoPausa, IconoPregunta, IconoReanudar, IconoRepasar, IconoTerminar } from "./Iconos";
import "./Botonera.css";

const CERCA_PX = 28; // a esta distancia del mouse, la píldora chica se abre
const TARDA_EN_ATENUARSE_MS = 1500;

export default function Botonera() {
  const [estado, setEstado] = useState<EstadoBotonera | null>(null);
  const [abierta, setAbierta] = useState(true);
  const [cartel, setCartel] = useState<string | null>(null);
  const [aviso, setAviso] = useState<EstadoBotonera["marca"]>(null);
  const [nota, setNota] = useState<string | null>(null);
  const [confirmar, setConfirmar] = useState(false); // apretó Terminar: falta el sí
  const [, latido] = useState(0);
  const pildora = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const dejar = escucharEstado(setEstado);
    dejar.then(() => mandarAccion("lista"));
    const reloj = setInterval(() => latido((n) => n + 1), 500);
    return () => {
      dejar.then((f) => f());
      clearInterval(reloj);
    };
  }, []);

  // La ventana es transparente y más grande que la píldora. Miramos dónde está el mouse para dejar pasar
  // los clics que caen afuera (llegan a Zoom) y para abrirla cuando se acerca.
  useEffect(() => {
    const ventana = getCurrentWindow();
    let pasan: boolean | null = null;
    let ultimaVezCerca = Date.now();
    let mirando = false;
    const mirar = async () => {
      if (mirando || !pildora.current) return;
      mirando = true;
      try {
        const [mouse, origen] = await Promise.all([cursorPosition(), ventana.innerPosition()]);
        const x = (mouse.x - origen.x) / devicePixelRatio;
        const y = (mouse.y - origen.y) / devicePixelRatio;
        const r = pildora.current.getBoundingClientRect();
        const lejos = Math.max(r.left - x, x - r.right, r.top - y, y - r.bottom);
        if (lejos <= CERCA_PX) ultimaVezCerca = Date.now();
        setAbierta(Date.now() - ultimaVezCerca < TARDA_EN_ATENUARSE_MS);
        if (pasan !== lejos > 0) {
          pasan = lejos > 0;
          await ventana.setIgnoreCursorEvents(pasan);
          if (pasan) setCartel(null);
        }
      } catch (e) {
        console.error(e);
      } finally {
        mirando = false;
      }
    };
    const cada = setInterval(mirar, 100);
    return () => clearInterval(cada);
  }, []);

  // al soltarla en otro lugar, se guarda para la próxima clase
  useEffect(() => {
    let espera: ReturnType<typeof setTimeout>;
    const dejar = getCurrentWindow().onMoved(({ payload: p }) => {
      clearTimeout(espera);
      espera = setTimeout(() => mandarPosicion(p.x, p.y), 400);
    });
    return () => {
      clearTimeout(espera);
      dejar.then((f) => f());
    };
  }, []);

  const marca = estado?.marca ?? null;
  useEffect(() => {
    if (!marca) return;
    setAviso(marca);
    const fin = setTimeout(() => setAviso(null), 1600);
    return () => clearTimeout(fin);
  }, [marca?.n]);

  // al activar o apagar las preguntas, lo confirma un momento en el cartel
  const activas = estado?.preguntas.activas;
  const antes = useRef(activas);
  useEffect(() => {
    if (antes.current === undefined || antes.current === activas) {
      antes.current = activas;
      return;
    }
    antes.current = activas;
    setNota(activas ? `Preguntas activadas, cada ${estado?.preguntas.cadaMin} min` : "Preguntas apagadas");
    const fin = setTimeout(() => setNota(null), 2000);
    return () => clearTimeout(fin);
  }, [activas]);

  // la confirmación se cancela sola si la píldora se achica o pasan 6 segundos
  useEffect(() => {
    if (!abierta) setConfirmar(false);
  }, [abierta]);
  useEffect(() => {
    if (!confirmar) return;
    const fin = setTimeout(() => setConfirmar(false), 6000);
    return () => clearTimeout(fin);
  }, [confirmar]);

  if (!estado) return null;
  const { desde, pausadaDesde, cerrada } = estado;
  const { terminaA } = estado;
  const alerta = estado.sinAudio || cerrada !== null || terminaA !== null; // en rojo y siempre abierta
  const enPausa = pausadaDesde !== null;
  const reloj = minuto(Math.max(0, Date.now() - (pausadaDesde ?? desde)) / 1000);
  const rotulo = cerrada ? `${cerrada.app} se cerró ${minuto(Math.max(0, Date.now() - cerrada.desde) / 1000)}`
    : terminaA !== null ? `Termino en ${minuto(Math.max(0, terminaA - Date.now()) / 1000)}`
    : estado.sinAudio ? "Sin audio" : enPausa ? `En pausa ${reloj}` : reloj;
  const texto = aviso
    ? aviso.guardada ? (aviso.tipo === "importante" ? "Marcado como importante" : "Marcado para repasar") : "No se pudo guardar la marca"
    : nota ?? cartel;

  const boton = (accion: AccionBotonera, nombre: string, icono: ReactNode, deshabilitado = false) => (
    <button
      className={aviso?.guardada && aviso.tipo === accion ? `accion marcado ${accion}` : "accion"}
      aria-label={nombre}
      disabled={deshabilitado}
      onMouseEnter={() => setCartel(nombre)}
      onMouseLeave={() => setCartel(null)}
      onClick={() => { setCartel(null); mandarAccion(accion); }}
    >
      {icono}
    </button>
  );

  if (confirmar)
    return (
      <>
        <div className="cartel" />
        <div className="botonera confirmar" ref={pildora} style={{ "--acento": estado.acento } as React.CSSProperties}>
          <span className="pregunta" data-tauri-drag-region>¿Terminar la clase?</span>
          <button className="no" onClick={() => setConfirmar(false)}>Seguir</button>
          <button className="revisar" onClick={() => { setConfirmar(false); mandarAccion("terminar"); }}>Terminar</button>
        </div>
      </>
    );

  // los avisos importantes la mantienen abierta aunque el mouse esté lejos
  if (!abierta && !alerta && !aviso && !nota)
    return (
      <div className="botonera chica" ref={pildora} data-tauri-drag-region>
        <i className={enPausa ? "punto pausa" : "punto"} />
        <span>{rotulo}</span>
        <i className="raya" />
      </div>
    );

  return (
    <>
      <div className={aviso && !aviso.guardada ? "cartel mal" : "cartel"} role="status">{texto}</div>
      <div className={alerta ? "botonera sin-audio" : "botonera"} ref={pildora} style={{ "--acento": estado.acento } as React.CSSProperties}>
        <div className="reloj" data-tauri-drag-region title="Arrastrá para moverla">
          <i className={enPausa ? "punto pausa" : "punto"} />
          <span>{rotulo}</span>
        </div>
        <i className="separador" />
        {boton("importante", "Marcar importante", <IconoImportante lleno={aviso?.guardada && aviso.tipo === "importante"} />, enPausa || cerrada !== null)}
        {boton("repasar", "Marcar para repasar", <IconoRepasar lleno={aviso?.guardada && aviso.tipo === "repasar"} />, enPausa || cerrada !== null)}
        {enPausa ? boton("reanudar", "Reanudar transcripción", <IconoReanudar />, cerrada !== null) : boton("pausar", "Pausar transcripción", <IconoPausa />, cerrada !== null)}
        {cerrada === null && ( // con la app cerrada no hay de qué preguntar, y el rótulo necesita el lugar
          <button className={activas ? "accion activa" : "accion"} aria-label="Preguntas en vivo" aria-pressed={activas}
            onMouseEnter={() => setCartel(activas ? "Apagar preguntas" : "Activar preguntas")} onMouseLeave={() => setCartel(null)}
            onClick={() => { setCartel(null); mandarAccion("preguntas"); }}>
            <IconoPregunta />
          </button>
        )}
        <button className="accion" aria-label="Terminar clase" onMouseEnter={() => setCartel("Terminar clase")}
          onMouseLeave={() => setCartel(null)} onClick={() => { setCartel(null); setConfirmar(true); }}>
          <IconoTerminar />
        </button>
        <i className="separador" />
        {terminaA !== null ? (
          <button className="revisar" onClick={() => mandarAccion("seguir")}>Sigue</button>
        ) : alerta ? (
          <button className="revisar" onClick={() => mandarAccion("abrir")}>Revisar</button>
        ) : (
          boton("abrir", "Abrir Focus", <IconoAbrir />)
        )}
      </div>
    </>
  );
}

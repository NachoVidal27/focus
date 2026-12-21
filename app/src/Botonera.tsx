// La píldora flotante de la clase (H8 a H12): marcar, pausar y volver a Focus, siempre encima de Zoom.
import { cursorPosition, getCurrentWindow } from "@tauri-apps/api/window";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { escucharEstado, mandarAccion, mandarPosicion, type AccionBotonera, type EstadoBotonera } from "./canalBotonera";
import { minuto } from "./formato";
import { IconoAbrir, IconoImportante, IconoPausa, IconoReanudar, IconoRepasar } from "./Iconos";
import "./Botonera.css";

const CERCA_PX = 28; // a esta distancia del mouse, la píldora chica se abre
const TARDA_EN_ATENUARSE_MS = 1500;

export default function Botonera() {
  const [estado, setEstado] = useState<EstadoBotonera | null>(null);
  const [abierta, setAbierta] = useState(true);
  const [cartel, setCartel] = useState<string | null>(null);
  const [aviso, setAviso] = useState<EstadoBotonera["marca"]>(null);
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

  if (!estado) return null;
  const { desde, pausadaDesde, sinAudio } = estado;
  const enPausa = pausadaDesde !== null;
  const reloj = minuto(Math.max(0, Date.now() - (pausadaDesde ?? desde)) / 1000);
  const texto = aviso
    ? aviso.guardada ? (aviso.tipo === "importante" ? "Marcado como importante" : "Marcado para repasar") : "No se pudo guardar la marca"
    : cartel;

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

  // los avisos importantes la mantienen abierta aunque el mouse esté lejos
  if (!abierta && !sinAudio && !aviso)
    return (
      <div className="botonera chica" ref={pildora} data-tauri-drag-region>
        <i className={enPausa ? "punto pausa" : "punto"} />
        <span>{enPausa ? `En pausa ${reloj}` : reloj}</span>
        <i className="raya" />
      </div>
    );

  return (
    <>
      <div className={aviso && !aviso.guardada ? "cartel mal" : "cartel"} role="status">{texto}</div>
      <div className={sinAudio ? "botonera sin-audio" : "botonera"} ref={pildora} style={{ "--acento": estado.acento } as React.CSSProperties}>
        <div className="reloj" data-tauri-drag-region title="Arrastrá para moverla">
          <i className={enPausa ? "punto pausa" : "punto"} />
          <span>{sinAudio ? "Sin audio" : enPausa ? `En pausa ${reloj}` : reloj}</span>
        </div>
        <i className="separador" />
        {boton("importante", "Marcar importante", <IconoImportante lleno={aviso?.guardada && aviso.tipo === "importante"} />, enPausa)}
        {boton("repasar", "Marcar para repasar", <IconoRepasar lleno={aviso?.guardada && aviso.tipo === "repasar"} />, enPausa)}
        {enPausa ? boton("reanudar", "Reanudar transcripción", <IconoReanudar />) : boton("pausar", "Pausar transcripción", <IconoPausa />)}
        <i className="separador" />
        {sinAudio ? (
          <button className="revisar" onClick={() => mandarAccion("abrir")}>Revisar</button>
        ) : (
          boton("abrir", "Abrir Focus", <IconoAbrir />)
        )}
      </div>
    </>
  );
}

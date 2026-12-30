// Ventana principal: el menú lateral, qué pantalla se está viendo y los avisos que llegan del motor.
// Cada pantalla vive en su archivo: Panel, Calendario, Biblioteca, IniciarClase, Transcripcion y Configuracion.
// Acá también corren los recordatorios: Focus queda en la bandeja y esta ventana sigue viva aunque no se vea.
import { getCurrentWindow } from "@tauri-apps/api/window";
import { disable as noArrancarConWindows, enable as arrancarConWindows, isEnabled as arrancaConWindows } from "@tauri-apps/plugin-autostart";
import { isPermissionGranted, requestPermission, sendNotification } from "@tauri-apps/plugin-notification";
import { useEffect, useRef, useState } from "react";
import "./App.css";
import { ACENTOS, cambiarApariencia, type Apariencia } from "./apariencia";
import { BarraVentana } from "./BarraVentana";
import {
  avisarUnaVez, borrarClase, borrarEvento, crearClase, cuestionarioDe, descartarFecha, fechasPendientes, gastoDelMes, guardarAjuste, guardarEvento, guardarMarca,
  guardarRespuestasTelegram,
  leerAjustes, listarClases, listarEventos, listarHorarios, listarMaterias, marcasDe, numeroDe, pausasDe, preguntasPara, resumenDe, segmentos,
  terminarClase, type Alcance, type CitaClase, type Clase, type FechaDetectada, type Gasto, type Idioma, type Pregunta,
} from "./base";
import { abrirAviso, cerrarAviso, escucharAviso, type AccionAviso } from "./canalAviso";
import { Calendario, FormEvento, type Agenda, type Borrador } from "./Calendario";
import { diasHasta, fechaDe, leerDias, recordatoriosDeAhora } from "./fechas";
import { PantallaMateria, type Pestana } from "./Material";
import { MateriasYHorarios, Recordatorios } from "./Materias";
import { DescargaModelos, porcentaje, tieneModelo } from "./Modelos";
import { Panel } from "./Panel";
import { PrimerUso, type EstadoModelos, type EstadoPc, type EstadoPrueba } from "./PrimerUso";
import {
  abrirBotonera, cerrarBotonera, escucharAccion, escucharPosicion, mandarEstado, type AccionBotonera, type EstadoBotonera,
} from "./canalBotonera";
import { Chat } from "./Chat";
import { ListaClases, VistaClase, VistaTema, type Abierta } from "./Biblioteca";
import { Configuracion, type EstadoClave } from "./Configuracion";
import { Estudio, Simulacro } from "./Cuestionario";
import { dolares, nombreApp } from "./formato";
import { IconoBiblioteca, IconoCalendario, IconoCerrar, IconoConfiguracion, IconoPanel } from "./Iconos";
import { IniciarClase, opcionesDeApp } from "./IniciarClase";
import { enviar, escucharMotor, type AppConAudio, type EventoMotor } from "./motor";
import { HORA_PREGUNTA, TarjetaTelegram, type EstadoTelegram } from "./Telegram";
import { ClaseEnVivo, VistaTranscripcion, type Linea } from "./Transcripcion";

type Fase = "inicio" | "cargando" | "grabando" | "procesando";
type Vista =
  | { tipo: "panel" }
  | { tipo: "calendario" }
  | { tipo: "lista"; materia: string | null; pestana?: Pestana }
  | { tipo: "clase"; id: number }
  | { tipo: "tema"; id: number; indice: number }
  | { tipo: "transcripcion"; id: number; segundo?: number }
  | { tipo: "estudio"; alcance: Alcance; ronda: number; volver: Vista }
  | { tipo: "simulacro"; alcance: Alcance; volver: Vista }
  | { tipo: "iniciar" }
  | { tipo: "vivo" }
  | { tipo: "configuracion" };

const BIBLIOTECA: Vista = { tipo: "lista", materia: null };
const PANEL: Vista = { tipo: "panel" };
const SIN_AGENDA: Agenda = { materias: [], horarios: [], eventos: [], pendientes: [] };
type Toast = { clave: string; titulo: string; cuerpo: string; materia?: string };
const idDe = (v: Vista) => ("id" in v ? v.id : null);

export default function App({ aparienciaInicial }: { aparienciaInicial: Apariencia }) {
  const [vista, setVista] = useState<Vista>(PANEL);
  const [agenda, setAgenda] = useState<Agenda>(SIN_AGENDA);
  const [ajustes, setAjustes] = useState<Record<string, string>>({});
  const [citas, setCitas] = useState<CitaClase[]>([]); // las que marca el chat en la biblioteca
  const [borrador, setBorrador] = useState<Borrador | null>(null);
  const [conWindows, setConWindows] = useState<boolean | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [fase, setFase] = useState<Fase>("inicio");
  const [enCurso, setEnCurso] = useState<{ id: number; materia: string; app: string } | null>(null);
  const [ultimaMateria, setUltimaMateria] = useState<string | null>(null);
  const [terminando, setTerminando] = useState(false);
  const [lineas, setLineas] = useState<Linea[]>([]);
  const [silencio, setSilencio] = useState(false);
  const [desde, setDesde] = useState(0); // hora (en ms) del segundo 0 de la clase en curso
  const [pausadaDesde, setPausadaDesde] = useState<number | null>(null);
  const [terminaA, setTerminaA] = useState<number | null>(null); // la clase termina sola por silencio a esta hora
  const [cerradaDesde, setCerradaDesde] = useState<number | null>(null); // la app de la clase se cerró
  const [preguntasVivo, setPreguntasVivo] = useState(false); // apagadas al empezar cada clase (H13)
  const [sinResponder, setSinResponder] = useState(0);
  const [salirA, setSalirA] = useState<Vista | null>(null); // quiso salir en la mitad de un simulacro
  const rindiendo = useRef(false);
  const [marca, setMarca] = useState<EstadoBotonera["marca"]>(null);
  const [progreso, setProgreso] = useState<{ id: number; porcentaje: number } | null>(null);
  const [apps, setApps] = useState<AppConAudio[]>([]);
  const [appAudio, setAppAudio] = useState("Zoom.exe");
  const [clases, setClases] = useState<Clase[]>([]);
  const [abierta, setAbierta] = useState<Abierta | null>(null);
  const [clave, setClave] = useState<EstadoClave>({ estado: "falta" });
  const [telegram, setTelegram] = useState<EstadoTelegram | null>(null);
  const [gasto, setGasto] = useState<Gasto | null>(null);
  const [apariencia, setApariencia] = useState(aparienciaInicial);
  const [error, setError] = useState<string | null>(null);
  const [primerUso, setPrimerUso] = useState<number | "leyendo" | null>("leyendo"); // el paso del wizard; null: ya se hizo
  const [modelos, setModelos] = useState<EstadoModelos | null>(null);
  const [pc, setPc] = useState<EstadoPc | null>(null);
  const [prueba, setPrueba] = useState<EstadoPrueba | null>(null);

  // los eventos llegan en una función registrada una sola vez: leemos lo actual desde referencias
  const vistaActual = useRef(vista);
  vistaActual.current = vista;
  const cursoActual = useRef(enCurso);
  cursoActual.current = enCurso;

  const posicionBotonera = useRef<string | null>(null);
  const estadoBotonera: EstadoBotonera = {
    acento: ACENTOS[apariencia.acento], desde, pausadaDesde, sinAudio: silencio, marca, terminaA,
    preguntas: { activas: preguntasVivo, cadaMin: Number(ajustes.preguntas_cada ?? 15) },
    cerrada: cerradaDesde !== null && enCurso ? { app: nombreApp(enCurso.app), desde: cerradaDesde } : null,
  };
  const botoneraActual = useRef(estadoBotonera);
  botoneraActual.current = estadoBotonera;

  const mostrarError = (e: unknown) => setError(String(e));
  const agendaActual = useRef(agenda);
  agendaActual.current = agenda;
  const ajustesActuales = useRef(ajustes);
  ajustesActuales.current = ajustes;
  const avisar = (t: Toast) => setToasts((ts) => [...ts.filter((x) => x.clave !== t.clave), t].slice(-3));

  async function refrescarAgenda() {
    try {
      const [materias, horarios, eventos, pendientes] = await Promise.all([
        listarMaterias(), listarHorarios(), listarEventos(), fechasPendientes(fechaDe(new Date())),
      ]);
      setAgenda({ materias, horarios, eventos, pendientes });
    } catch (e) {
      mostrarError(e);
    }
  }

  /** Cambió algo que también está en la nube (una fecha, la hora de la pregunta...). Sin Telegram conectado no hace nada. */
  const avisarTelegram = () => enviar({ cmd: "telegram", accion: "sincronizar" }).catch(mostrarError);

  /** El wizard aparece la primera vez. A quien ya usaba Focus no se le muestra, aunque nunca lo haya hecho. */
  async function verSiEsElPrimerUso() {
    let paso: number | null = null;
    try {
      const [a, clases, materias] = await Promise.all([leerAjustes(), listarClases(), listarMaterias()]);
      if (a.primer_uso !== undefined) paso = a.primer_uso === "listo" ? null : Number(a.primer_uso);
      else if (clases.length === 0 && materias.length === 0) paso = 0;
    } catch (e) {
      mostrarError(e);
    }
    setPrimerUso(paso);
    // sin wizard, lo que falte de los modelos se baja solo; con wizard, recién al apretar "Empezar"
    enviar({ cmd: "modelos", accion: paso === null ? "bajar" : "estado" }).catch(mostrarError);
  }

  const irAPaso = (paso: number) => {
    setPrimerUso(paso);
    guardarAjuste("primer_uso", String(paso)).catch(mostrarError);
  };
  const terminarPrimerUso = () => {
    setPrimerUso(null);
    setError(null);
    guardarAjuste("primer_uso", "listo").then(refrescarAjustes).catch(mostrarError);
  };

  const refrescarAjustes = () => leerAjustes().then(setAjustes).catch(mostrarError);

  /** Cada medio minuto: ¿hay que avisar algo? Cada aviso sale una sola vez (lo anota la tabla avisos). */
  async function revisarRecordatorios() {
    const a = agendaActual.current;
    const lista = recordatoriosDeAhora(a.eventos, a.materias, a.horarios, leerDias(ajustesActuales.current.aviso_dias));
    for (const r of lista) {
      if (!(await avisarUnaVez(r.clave))) continue;
      if (await isPermissionGranted()) sendNotification({ title: r.titulo, body: r.cuerpo });
      avisar({ clave: r.clave, titulo: r.titulo, cuerpo: r.cuerpo, materia: r.clase?.materia.nombre });
    }
  }
  const refrescarGasto = () => gastoDelMes().then(setGasto).catch(mostrarError);

  /** Vuelve a leer la lista y, si hay una clase abierta, también sus datos. */
  async function refrescar() {
    try {
      const lista = await listarClases();
      setClases(lista);
      const clase = lista.find((c) => c.id === idDe(vistaActual.current));
      if (!clase) return;
      const datos = { clase, segmentos: await segmentos(clase.id), marcas: await marcasDe(clase.id), pausas: await pausasDe(clase.id),
        ...(await resumenDe(clase.id)),
        cuestionario: await cuestionarioDe(clase.id) };
      if (idDe(vistaActual.current) === clase.id) setAbierta(datos); // por si mientras tanto se abrió otra
    } catch (e) {
      mostrarError(e);
    }
  }

  const claseVista = idDe(vista);
  useEffect(() => {
    refrescar();
  }, [claseVista]);

  useEffect(() => {
    refrescarAgenda();
    refrescarAjustes();
    isPermissionGranted().then((si) => { if (!si) return requestPermission(); }).catch(() => {});
    // arrancar con Windows viene prendido en el instalador; en desarrollo no, porque abriría una ventana sin la página
    arrancaConWindows().then(async (si) => {
      const a = await leerAjustes();
      if (!si && !a.con_windows && import.meta.env.PROD) {
        await arrancarConWindows();
        await guardarAjuste("con_windows", "1");
        si = true;
      }
      setConWindows(si);
    }).catch(() => setConWindows(null));
    const reloj = setInterval(() => revisarRecordatorios().catch(() => {}), 30_000);
    return () => clearInterval(reloj);
  }, []);

  // apenas se carga la agenda, se revisa una vez (por si Focus arrancó justo antes de una clase)
  useEffect(() => {
    if (agenda !== SIN_AGENDA) revisarRecordatorios().catch(() => {});
  }, [agenda]);

  useEffect(() => {
    if (fase === "grabando") mandarEstado(botoneraActual.current).catch(mostrarError);
  }, [fase, apariencia.acento, desde, pausadaDesde, silencio, cerradaDesde, terminaA, marca, preguntasVivo, ajustes.preguntas_cada]);

  async function traerVentana() {
    const ventana = getCurrentWindow();
    await ventana.unminimize();
    await ventana.show();
    await ventana.setFocus();
  }

  /** Terminó la grabación, bien o mal: vuelve la ventana y se va la botonera. */
  const guardarBotonera = () => {
    setPreguntasVivo(false);
    traerVentana().then(cerrarBotonera).then(cerrarAviso).catch(mostrarError);
  };

  const cambiarPreguntas = () =>
    enviar({ cmd: "preguntas_vivo", activas: !botoneraActual.current.preguntas.activas, cada_min: botoneraActual.current.preguntas.cadaMin })
      .catch(mostrarError);

  async function contarSinResponder(claseId: number) {
    const n = (await preguntasPara({ vivo: claseId })).length;
    if (cursoActual.current?.id === claseId) setSinResponder(n);
    return n;
  }

  const responderEnVivo = () => {
    const clase = cursoActual.current;
    if (clase) setVista({ tipo: "estudio", alcance: { vivo: clase.id }, ronda: Date.now(), volver: { tipo: "vivo" } });
  };

  function alAviso(accion: AccionAviso) {
    cerrarAviso().catch(mostrarError);
    if (accion === "cerrar") return;
    responderEnVivo();
    traerVentana().catch(mostrarError);
  }

  async function marcar(tipo: "importante" | "repasar") {
    const clase = cursoActual.current;
    if (!clase) return;
    const segundo = (Date.now() - botoneraActual.current.desde) / 1000;
    let guardada = true;
    try {
      await guardarMarca(clase.id, tipo, segundo);
    } catch (e) {
      guardada = false;
      mostrarError(e);
    }
    setMarca((previa) => ({ n: (previa?.n ?? 0) + 1, tipo, guardada }));
  }

  function alApretar(accion: AccionBotonera) {
    if (accion === "lista") mandarEstado(botoneraActual.current).catch(mostrarError);
    else if (accion === "pausar" || accion === "reanudar" || accion === "seguir") enviar({ cmd: accion }).catch(mostrarError);
    else if (accion === "abrir") {
      setVista({ tipo: "vivo" });
      traerVentana().catch(mostrarError);
    } else if (accion === "preguntas") cambiarPreguntas();
    else if (accion === "terminar") terminar(); // la botonera ya pidió confirmación
    else marcar(accion);
  }

  /** La ventana se recargó (por ejemplo, al volver de una suspensión): retoma la clase que el motor sigue grabando. */
  async function retomar(e: Extract<EventoMotor, { evento: "sesion" }>) {
    if (e.clase_id === null) {
      if (!cursoActual.current) await cerrarBotonera(); // quedó una botonera sin clase
      return;
    }
    const id = e.clase_id;
    if (e.estado === "procesando") {
      setFase("procesando");
      setProgreso((p) => p ?? { id, porcentaje: 0 });
      return;
    }
    if (cursoActual.current?.id === id) return; // no se perdió nada
    const clase = (await listarClases()).find((c) => c.id === id);
    setEnCurso({ id, materia: clase?.materia ?? "", app: e.app ?? clase?.app ?? "" });
    setFase(e.estado);
    setVista({ tipo: "vivo" });
    if (e.estado !== "grabando") return;
    const inicio = Date.now() - (e.segundo ?? 0) * 1000;
    setDesde(inicio);
    botoneraActual.current = { ...botoneraActual.current, desde: inicio };
    setPausadaDesde(e.pausa_s == null ? null : inicio + e.pausa_s * 1000);
    setCerradaDesde(e.cerrada_s == null ? null : inicio + e.cerrada_s * 1000);
    setSilencio(!!e.callada);
    setTerminaA(e.termina_en_s == null ? null : Date.now() + e.termina_en_s * 1000);
    setPreguntasVivo(!!e.preguntas);
    contarSinResponder(id).catch(mostrarError);
    setLineas((await segmentos(id)).map(({ inicio_s, texto }) => ({ inicio_s, texto })));
    await abrirBotonera(posicionBotonera.current);
  }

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
          // el aviso de otra clase (por ejemplo, una que se retomó al abrir) no toca la que está en curso
          if (cursoActual.current && cursoActual.current.id !== e.clase_id) {
            refrescar();
            break;
          }
          if (e.estado === "lista") {
            setFase("inicio");
            setEnCurso(null);
            setProgreso(null);
          } else setFase(e.estado);
          if (e.estado === "grabando") {
            const inicio = Date.now();
            setDesde(inicio);
            botoneraActual.current = { ...botoneraActual.current, desde: inicio };
            // recién al estar la botonera a la vista se minimiza la ventana
            abrirBotonera(posicionBotonera.current).then(() => getCurrentWindow().minimize()).catch(mostrarError);
          }
          if (e.estado === "procesando") {
            if (cursoActual.current?.id === e.clase_id) guardarBotonera();
            setProgreso({ id: e.clase_id, porcentaje: 0 });
            setTerminando(false);
            if (vistaActual.current.tipo === "vivo") setVista({ tipo: "clase", id: e.clase_id });
          }
          refrescar();
          break;
        case "texto":
          setLineas((ls) => [...ls, { inicio_s: e.inicio_s, texto: e.texto }]);
          break;
        case "aviso":
          setSilencio(e.activo);
          break;
        case "pausa":
          setPausadaDesde(e.activa ? botoneraActual.current.desde + e.segundo * 1000 : null);
          break;
        case "fin_por_silencio":
          setTerminaA(e.termina_en_s === null ? null : Date.now() + e.termina_en_s * 1000);
          break;
        case "app":
          setSilencio(false);
          setCerradaDesde(e.abierta ? null : botoneraActual.current.desde + e.segundo * 1000);
          break;
        case "sesion":
          retomar(e).catch(mostrarError);
          break;
        case "progreso":
          // también llega al retomar una clase que quedó a medias, aunque nos perdimos su "procesando"
          setFase("procesando");
          setProgreso({ id: e.clase_id, porcentaje: e.porcentaje });
          break;
        case "resumen":
          refrescarGasto();
          refrescar();
          break;
        case "cuestionario":
          refrescarGasto();
          refrescar();
          break;
        case "preguntas":
          refrescarGasto();
          contarSinResponder(e.clase_id).then((n) => {
            if (botoneraActual.current.preguntas.activas) return abrirAviso(n, botoneraActual.current.acento); // si no, la clase ya terminó
          }).catch(mostrarError);
          break;
        case "preguntas_vivo":
          if (e.clase_id !== cursoActual.current?.id) break;
          setPreguntasVivo(e.activas);
          if (e.mensaje) {
            setError(`Preguntas en vivo apagadas. ${e.mensaje}`);
            const cuerpo = e.mensaje; // la ventana está minimizada: se avisa también por Windows
            isPermissionGranted().then((si) => { if (si) sendNotification({ title: "Preguntas en vivo apagadas", body: cuerpo }); }).catch(() => {});
          }
          break;
        case "fechas":
          refrescarAgenda();
          avisar({ clave: `fechas:${e.clase_id}`, titulo: e.cantidad === 1 ? "Se dijo una fecha en clase" : `Se dijeron ${e.cantidad} fechas en clase`,
            cuerpo: "Revisalas en el calendario para agregarlas o descartarlas." });
          break;
        case "telegram":
          setTelegram({ estado: e.estado, mensaje: e.mensaje, bot: e.bot, codigo: e.codigo });
          break;
        case "respuestas_telegram":
          // recién con las respuestas guardadas se le confirma a la nube, que entonces las borra
          guardarRespuestasTelegram(e.respuestas).then(avisarTelegram).catch(mostrarError);
          break;
        case "clave":
          setClave({ estado: e.estado, mensaje: e.mensaje });
          break;
        case "modelos":
          setModelos(e);
          break;
        case "pc":
          setPc(e);
          break;
        case "prueba":
          setPrueba(e);
          break;
        case "esperando_modelo":
          // la clase quedó guardada, pero su transcripción final espera a que se baje el modelo grande
          if (cursoActual.current?.id === e.clase_id) {
            guardarBotonera();
            setEnCurso(null);
            if (vistaActual.current.tipo === "vivo") setVista({ tipo: "clase", id: e.clase_id });
          }
          setFase("inicio");
          setProgreso(null);
          setTerminando(false);
          refrescar();
          break;
        case "error":
          setError(e.mensaje);
          if (e.clase_id !== undefined) {
            setFase("inicio");
            setProgreso(null);
            setTerminando(false);
            if (e.clase_id === cursoActual.current?.id) {
              guardarBotonera();
              // si la clase ni siquiera arrancó (por ejemplo, la app no estaba abierta), no la guardamos
              borrarClase(e.clase_id).then(refrescar);
              setEnCurso(null);
              if (vistaActual.current.tipo === "vivo") setVista({ tipo: "iniciar" });
            } else refrescar();
          }
          break;
        case "motor_cerrado":
          setError("El motor de transcripción se cerró. Reiniciá Focus.");
          setFase("inicio");
          if (cursoActual.current) guardarBotonera();
          break;
      }
    };
    const escuchas = [
      escucharMotor(alRecibir),
      escucharAccion(alApretar),
      escucharAviso(alAviso),
      escucharPosicion((p) => {
        posicionBotonera.current = p;
        guardarAjuste("botonera", p).catch(mostrarError);
      }),
    ];
    verSiEsElPrimerUso();
    enviar({ cmd: "clave" }).catch(mostrarError);
    enviar({ cmd: "telegram", accion: "estado" }).catch(() => {});
    enviar({ cmd: "apps" }).catch(() => {}); // si falla, ya lo avisó la línea anterior
    leerAjustes().then((a) => {
      if (a.app_audio) setAppAudio(a.app_audio);
      posicionBotonera.current = a.botonera ?? null;
      return enviar({ cmd: "sesion" }); // después de leer dónde va la botonera, por si hay que reabrirla
    }).catch(mostrarError);
    refrescarGasto();
    return () => {
      escuchas.forEach((e) => e.then((f) => f()));
    };
  }, []);

  async function empezar(materia: string, app: string, idioma: Idioma) {
    setError(null);
    setLineas([]);
    setSilencio(false);
    setPausadaDesde(null);
    setCerradaDesde(null);
    setTerminaA(null);
    setMarca(null);
    setPreguntasVivo(false);
    setSinResponder(0);
    setUltimaMateria(materia);
    try {
      const id = await crearClase(materia, app, idioma);
      setEnCurso({ id, materia, app });
      setFase("cargando");
      setVista({ tipo: "vivo" });
      await enviar({ cmd: "iniciar", clase_id: id, app });
    } catch (e) {
      mostrarError(e);
      setFase("inicio");
      setEnCurso(null);
      setVista({ tipo: "iniciar" });
    }
  }

  async function terminar() {
    const clase = cursoActual.current; // por referencia: también la llama la botonera, desde un evento
    if (!clase) return;
    setTerminando(true);
    try {
      await terminarClase(clase.id);
      await enviar({ cmd: "terminar" });
    } catch (e) {
      setTerminando(false);
      mostrarError(e);
    }
  }

  /** Cambia de pantalla, salvo en la mitad de un simulacro: ahí primero pregunta. */
  const ir = (v: Vista) => (rindiendo.current ? setSalirA(v) : setVista(v));

  const verEnClase = (p: Pregunta) =>
    ir(p.tema_id === null ? { tipo: "transcripcion", id: p.clase_id } : { tipo: "tema", id: p.clase_id, indice: p.indice });

  const abrirCuestionario = (alcance: Alcance) => setVista({ tipo: "estudio", alcance, ronda: 0, volver: vista });

  /** Al terminar las de la clase en curso, la ventana se vuelve a minimizar y queda Zoom a la vista. */
  function salirDeEstudio(v: Extract<Vista, { tipo: "estudio" }>) {
    if (!("vivo" in v.alcance)) return setVista(v.volver);
    if (!cursoActual.current) return setVista({ tipo: "clase", id: v.alcance.vivo }); // la clase terminó mientras respondía
    contarSinResponder(v.alcance.vivo).catch(mostrarError);
    setVista({ tipo: "vivo" });
    if (fase === "grabando") getCurrentWindow().minimize().catch(mostrarError);
  }

  const materias = agenda.materias;
  const diasAviso = leerDias(ajustes.aviso_dias);

  function nombreDeClase(claseId: number) {
    const c = clases.find((x) => x.id === claseId);
    if (!c) return "";
    const dias = -diasHasta(c.inicio.slice(0, 10));
    return `${c.materia || "Sin materia"}, ${dias === 0 ? "hoy" : dias === 1 ? "ayer" : `hace ${dias} días`}`;
  }

  async function guardar(b: Borrador) {
    try {
      await guardarEvento(b);
      setBorrador(null);
      await refrescarAgenda();
      avisarTelegram();
    } catch (e) {
      mostrarError(e);
    }
  }

  const descartar = (f: FechaDetectada) => descartarFecha(f.id).then(refrescarAgenda).catch(mostrarError);
  const iniciarDesde = (materia: string | null) => {
    if (materia) setUltimaMateria(materia);
    setVista({ tipo: "iniciar" });
  };
  const abrirHorarios = () => setVista({ tipo: "configuracion" });
  const abiertaVista = abierta && abierta.clase.id === claseVista ? abierta : null;
  const numero = abiertaVista ? numeroDe(abiertaVista.clase, clases) : 0;
  const alcance = vista.tipo === "estudio" || vista.tipo === "simulacro" ? vista.alcance : null;
  const claseAlcance = alcance === null || "materia" in alcance ? null : "vivo" in alcance ? alcance.vivo : alcance.clase;
  const claseDelAlcance = clases.find((c) => c.id === claseAlcance);
  const materiaAlcance = alcance === null ? null : "materia" in alcance ? alcance.materia : (claseDelAlcance?.materia ?? "");
  const materiaVista = vista.tipo === "lista" ? vista.materia : (materiaAlcance ?? abiertaVista?.clase.materia ?? null);
  const enBiblioteca = vista.tipo === "lista" || claseVista !== null || alcance !== null;
  // el chat acompaña a la biblioteca, no a los cuestionarios: ahí sería soplarse
  // (sale de la lista de clases y no de la abierta, que tarda en cargar: el panel se cerraría al tocar una cita)
  const claseChat = clases.find((c) => c.id === claseVista);
  const materiaChat = vista.tipo === "lista" ? vista.materia : (claseChat?.materia ?? null);
  const listaClases = (materia: string | null) => (
    <ListaClases clases={clases} materias={materias} materia={materia} citas={citas}
      abrir={(id) => setVista({ tipo: "clase", id })} iniciar={() => (materia === null ? setVista({ tipo: "iniciar" }) : iniciarDesde(materia))} />
  );
  const enVivo = fase === "cargando" || fase === "grabando";
  const usado = gasto ? gasto.gastado + gasto.reservado : 0;
  const cambiarWindows = (si: boolean) =>
    (si ? arrancarConWindows() : noArrancarConWindows()).then(() => guardarAjuste("con_windows", si ? "1" : "0")).then(() => setConWindows(si)).catch(mostrarError);

  if (primerUso !== null)
    return (
      <div className="ventana">
        <BarraVentana enClase={false} />
        {primerUso !== "leyendo" && (
          <PrimerUso paso={primerUso} irA={irAPaso} terminar={terminarPrimerUso} aviso={error} pc={pc} modelos={modelos}
            clave={clave} alComprobar={() => setClave({ estado: "comprobando" })} gasto={gasto} alCambiarTope={refrescarGasto}
            materias={materias} horarios={agenda.horarios} semestre={ajustes.semestre} cambiaronMaterias={refrescarAgenda}
            apps={apps} prueba={prueba} conWindows={conWindows} alCambiarWindows={cambiarWindows} error={mostrarError} />
        )}
      </div>
    );

  return (
    <div className="ventana">
      <BarraVentana enClase={fase === "grabando"} />
      <div className="cuerpo">
        <nav className="menu" aria-label="Menú principal">
          {enVivo && (
            <Item activo={vista.tipo === "vivo"} abrir={() => ir({ tipo: "vivo" })}><i className="punto-grabando" />Clase en curso</Item>
          )}
          <Item activo={vista.tipo === "panel"} abrir={() => ir(PANEL)}><IconoPanel />Panel</Item>
          <Item activo={enBiblioteca && materiaVista === null} abrir={() => ir(BIBLIOTECA)}><IconoBiblioteca />Biblioteca</Item>
          <Item activo={vista.tipo === "calendario"} abrir={() => ir({ tipo: "calendario" })}><IconoCalendario />Calendario</Item>
          {materias.length > 0 && <div className="etiqueta">Materias</div>}
          {materias.map((m) => (
            <Item key={m.nombre} suave activo={enBiblioteca && materiaVista === m.nombre} abrir={() => ir({ tipo: "lista", materia: m.nombre })}>
              <i className="cuadrado" style={{ background: m.color }} /><span>{m.nombre}</span>
            </Item>
          ))}
          <div className="empuje" />
          <DescargaModelos chica modelos={modelos} alReintentar={() => enviar({ cmd: "modelos", accion: "bajar" }).catch(mostrarError)} />
          <Item activo={vista.tipo === "configuracion"} abrir={() => ir({ tipo: "configuracion" })}><IconoConfiguracion />Configuración</Item>
        </nav>

        <main key={JSON.stringify(vista.tipo === "lista" ? { ...vista, pestana: undefined } : vista)}>
          {error && (
            <div className="aviso mal" role="alert">
              <span>{error}</span>
              <button onClick={() => setError(null)} aria-label="Cerrar aviso"><IconoCerrar /></button>
            </div>
          )}
          {gasto && usado >= gasto.tope * 0.8 && vista.tipo !== "configuracion" && (
            <div className="aviso">
              <span>
                Ya usaste {dolares(usado)} de los {dolares(gasto.tope)} de Claude de este mes. Al llegar al tope, los resúmenes, las
                preguntas y el chat se pausan hasta que lo amplíes en Configuración.
              </span>
            </div>
          )}

          {vista.tipo === "panel" && (
            <Panel agenda={agenda} clases={clases} appAudio={appAudio} enClase={enVivo || fase === "procesando"} nombreDeClase={nombreDeClase}
              iniciar={iniciarDesde} abrirClase={(id) => setVista({ tipo: "clase", id })} editar={setBorrador} descartar={descartar}
              abrirHorarios={abrirHorarios} abrirCuestionario={abrirCuestionario} />
          )}
          {vista.tipo === "calendario" && (
            <Calendario agenda={agenda} nombreDeClase={nombreDeClase} diasAviso={diasAviso} conTelegram={telegram?.estado === "conectado"} editar={setBorrador} descartar={descartar}
              abrirHorarios={abrirHorarios} />
          )}
          {vista.tipo === "lista" && (vista.materia === null ? listaClases(null) : (
            <PantallaMateria materia={vista.materia} pestana={vista.pestana ?? "clases"} cambiar={(pestana) => setVista({ ...vista, pestana })}
              cuantasClases={clases.filter((c) => c.materia === vista.materia).length} hayClave={clave.estado === "guardada"}
              alGastar={refrescarGasto} error={mostrarError}>
              {listaClases(vista.materia)}
            </PantallaMateria>
          ))}
          {vista.tipo === "clase" && abiertaVista && (
            <VistaClase
              abierta={abiertaVista}
              numero={numero}
              citas={citas}
              progreso={progreso?.id === vista.id ? progreso.porcentaje : null}
              esperaModelo={modelos !== null && !tieneModelo(modelos, "grande")}
              hayClave={clave.estado === "guardada"}
              gasto={gasto}
              pedir={(express) => enviar({ cmd: "resumir", clase_id: vista.id, express }).catch(mostrarError)}
              volver={() => setVista({ tipo: "lista", materia: abiertaVista.clase.materia || null })}
              abrirTema={(indice) => setVista({ tipo: "tema", id: vista.id, indice })}
              abrirTranscripcion={() => setVista({ tipo: "transcripcion", id: vista.id })}
              abrirConfiguracion={() => setVista({ tipo: "configuracion" })}
              abrirCuestionario={() => abrirCuestionario({ clase: vista.id })}
              pedirPreguntas={(mas) => enviar({ cmd: "preguntas", clase_id: vista.id, mas }).catch(mostrarError)}
            />
          )}
          {vista.tipo === "tema" && abiertaVista && (
            <VistaTema abierta={abiertaVista} numero={numero} indice={vista.indice}
              volver={() => setVista({ tipo: "clase", id: vista.id })} abrirTema={(indice) => setVista({ ...vista, indice })}
              abrirCuestionario={(tema) => abrirCuestionario({ clase: vista.id, tema })} />
          )}
          {vista.tipo === "estudio" && (
            <Estudio alcance={vista.alcance} enClase={"vivo" in vista.alcance}
              titulo={`${"vivo" in vista.alcance ? "Preguntas de la clase" : "Cuestionario de estudio"} · ${materiaAlcance || "Sin materia"}${claseDelAlcance ? ` · Clase ${numeroDe(claseDelAlcance, clases)}` : ""}`}
              volver={() => salirDeEstudio(vista)} otraRonda={() => setVista({ ...vista, ronda: vista.ronda + 1 })}
              irASimulacro={() => setVista({ tipo: "simulacro", alcance: vista.alcance, volver: vista.volver })}
              verEnClase={verEnClase} error={mostrarError} />
          )}
          {vista.tipo === "simulacro" && (
            <Simulacro materias={[...new Set([...materias.map((m) => m.nombre), materiaAlcance ?? ""])].filter((m) => m || !materiaAlcance)}
              materiaInicial={materiaAlcance ?? ""} claseInicial={claseAlcance} temaInicial={("tema" in vista.alcance && vista.alcance.tema) || null}
              volver={() => ir(vista.volver)} irAEstudio={() => setVista({ tipo: "estudio", alcance: vista.alcance, ronda: 0, volver: vista.volver })}
              alRendir={(si) => { rindiendo.current = si; }} verEnClase={verEnClase} error={mostrarError} />
          )}
          {vista.tipo === "transcripcion" && abiertaVista && (
            <VistaTranscripcion abierta={abiertaVista} numero={numero} segundo={vista.segundo} volver={() => setVista({ tipo: "clase", id: vista.id })} />
          )}
          {vista.tipo === "iniciar" && (
            <IniciarClase
              materias={materias}
              materiaInicial={ultimaMateria}
              apps={apps}
              appInicial={appAudio}
              ocupada={enVivo ? "Ya hay una clase en curso." : fase === "procesando" ? "Esperá a que termine de procesarse la clase anterior."
                : modelos && !tieneModelo(modelos, "chico") ? `Falta bajar el modelo que transcribe. La descarga va por el ${porcentaje(modelos)}%.` : null}
              empezar={empezar}
              volver={() => setVista(PANEL)}
            />
          )}
          {vista.tipo === "vivo" && enCurso && (
            <ClaseEnVivo materia={enCurso.materia} app={nombreApp(enCurso.app)} cargando={fase === "cargando"} terminando={terminando} pausada={pausadaDesde !== null}
              cerrada={cerradaDesde !== null} terminaA={terminaA} silencio={silencio} lineas={lineas} terminar={terminar}
              pausar={(si) => enviar({ cmd: si ? "pausar" : "reanudar" }).catch(mostrarError)}
              seguir={() => enviar({ cmd: "seguir" }).catch(mostrarError)}
              preguntas={{ activas: preguntasVivo, pendientes: sinResponder, cambiar: cambiarPreguntas, responder: responderEnVivo }} />
          )}
          {vista.tipo === "configuracion" && gasto && (
            <Configuracion
              apariencia={apariencia}
              alCambiarApariencia={(a) => { setApariencia(a); cambiarApariencia(a).catch(mostrarError); }}
              clave={clave}
              alComprobar={() => setClave({ estado: "comprobando" })}
              gasto={gasto}
              alCambiarTope={refrescarGasto}
              apps={opcionesDeApp(apps, appAudio)}
              appAudio={appAudio}
              alCambiarApp={(app) => { setAppAudio(app); guardarAjuste("app_audio", app).catch(mostrarError); }}
              cadaMin={estadoBotonera.preguntas.cadaMin}
              alCambiarCada={(min) => guardarAjuste("preguntas_cada", String(min)).then(refrescarAjustes).catch(mostrarError)}
            />
          )}
          {vista.tipo === "configuracion" && (
            <div className="ajustes">
              <MateriasYHorarios materias={materias} horarios={agenda.horarios} semestre={ajustes.semestre}
                cambio={() => { refrescarAgenda(); refrescarAjustes(); }} error={mostrarError} />
              <div>
                <TarjetaTelegram telegram={telegram} hora={ajustes.telegram_hora ?? HORA_PREGUNTA} error={mostrarError}
                  alCambiarHora={(h) => guardarAjuste("telegram_hora", h).then(refrescarAjustes).then(avisarTelegram).catch(mostrarError)} />
                <Recordatorios dias={diasAviso.join(", ")}
                  alCambiarDias={(t) => guardarAjuste("aviso_dias", leerDias(t).join(",")).then(refrescarAjustes).then(avisarTelegram).catch(mostrarError)}
                  conWindows={conWindows}
                  alCambiarWindows={cambiarWindows} />
              </div>
            </div>
          )}
        </main>
      </div>

      {materiaChat !== null && (
        <Chat materia={materiaChat} clase={claseChat ? { id: claseChat.id, numero: numeroDe(claseChat, clases) } : null}
          numeroDeClase={(id) => { const c = clases.find((x) => x.id === id); return c ? numeroDe(c, clases) : 0; }}
          hayClave={clave.estado === "guardada"} enClase={enVivo}
          verCita={(c) => "material_id" in c ? enviar({ cmd: "material", accion: "abrir", id: c.material_id }).catch(mostrarError)
            : setVista(c.inicio_s === null ? { tipo: "clase", id: c.clase_id } : { tipo: "transcripcion", id: c.clase_id, segundo: c.inicio_s })}
          iluminar={setCitas} alto={ajustes.chat_alto === "1"}
          cambiarAlto={(alto) => guardarAjuste("chat_alto", alto ? "1" : "0").then(refrescarAjustes).catch(mostrarError)}
          abrirConfiguracion={() => setVista({ tipo: "configuracion" })} alGastar={refrescarGasto} />
      )}

      {salirA && (
        <div className="velo">
          <section className="tarjeta dialogo" role="alertdialog" aria-labelledby="salir-simulacro">
            <h2 id="salir-simulacro">¿Salir del simulacro?</h2>
            <p className="ayuda">Lo que respondiste no se guarda ni se corrige.</p>
            <div className="pie">
              <button className="secundario" onClick={() => { rindiendo.current = false; setVista(salirA); setSalirA(null); }}>Salir igual</button>
              <button className="primario" autoFocus onClick={() => setSalirA(null)}>Seguir con el simulacro</button>
            </div>
          </section>
        </div>
      )}

      {borrador && (
        <FormEvento agenda={agenda} borrador={borrador} guardar={guardar} cerrar={() => setBorrador(null)}
          borrar={(id) => borrarEvento(id).then(() => { setBorrador(null); avisarTelegram(); return refrescarAgenda(); }).catch(mostrarError)} />
      )}

      {toasts.length > 0 && (
        <div className="toasts" role="status">
          {toasts.map((t) => (
            <div key={t.clave} className="toast">
              <div className="fila-texto"><b>{t.titulo}</b><small>{t.cuerpo}</small></div>
              <div className="botones">
                {t.materia && !enVivo && (
                  <button className="primario chico" onClick={() => { setToasts((ts) => ts.filter((x) => x !== t)); iniciarDesde(t.materia!); }}>Iniciar sesión</button>
                )}
                {t.clave.startsWith("fechas:") && vista.tipo !== "calendario" && (
                  <button className="secundario chico" onClick={() => { setToasts((ts) => ts.filter((x) => x !== t)); setVista({ tipo: "calendario" }); }}>Ver</button>
                )}
                <button aria-label="Cerrar aviso" onClick={() => setToasts((ts) => ts.filter((x) => x !== t))}><IconoCerrar /></button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

type ItemProps = { activo: boolean; suave?: boolean; abrir: () => void; children: React.ReactNode };

function Item({ activo, suave, abrir, children }: ItemProps) {
  return (
    <button className={suave ? "item suave" : "item"} aria-current={activo ? "page" : undefined} onClick={abrir}>{children}</button>
  );
}

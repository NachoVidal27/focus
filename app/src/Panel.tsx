// Panel de inicio (H23): la próxima clase, lo que conviene repasar antes, la semana, la última clase
// y los próximos eventos. Es la primera pantalla al abrir Focus.
import { useEffect, useState } from "react";
import { cuentasDeClase, cuestionarioDe, marcasParaRepasar, preguntasPara, type Clase, type FechaDetectada, type TipoMarca } from "./base";
import { Detectada, Semana, type Agenda, type Borrador } from "./Calendario";
import { cuandoEs, diasHasta, faltan, fechaDe, lunesDe, proximaClase, sumarDias } from "./fechas";
import { minuto, nombreApp, plural } from "./formato";
import { IconoImportante, IconoPregunta, IconoRepasar } from "./Iconos";

type Props = {
  agenda: Agenda;
  clases: Clase[];
  appAudio: string;
  enClase: boolean;
  nombreDeClase: (claseId: number) => string;
  iniciar: (materia: string | null) => void;
  abrirClase: (id: number) => void;
  editar: (b: Borrador) => void;
  descartar: (f: FechaDetectada) => void;
  abrirHorarios: () => void;
  abrirCuestionario: (de: { clase: number } | { materia: string }) => void;
};

type Repaso = { clase_id: number; tipo: TipoMarca; segundo: number; tema: string | null };

export function Panel({ agenda, clases, appAudio, enClase, nombreDeClase, iniciar, abrirClase, editar, descartar, abrirHorarios, abrirCuestionario }: Props) {
  const [ahora, setAhora] = useState(new Date());
  const [repaso, setRepaso] = useState<Repaso[]>([]);
  const [ultima, setUltima] = useState<{ temas: number; importantes: number; primero: string | null } | null>(null);

  const [falladas, setFalladas] = useState(0);
  const [conPreguntas, setConPreguntas] = useState(false);

  useEffect(() => {
    const reloj = setInterval(() => setAhora(new Date()), 30_000);
    return () => clearInterval(reloj);
  }, []);

  const proxima = proximaClase(agenda.horarios, agenda.materias, ahora);
  const enCurso = proxima !== null && proxima.inicio <= ahora;
  const ultimaClase = clases.find((c) => c.fin && c.estado === "lista") ?? null;

  useEffect(() => {
    if (proxima) marcasParaRepasar(proxima.materia.nombre).then((r) => setRepaso(r.slice(0, 3))).catch(() => setRepaso([]));
    if (proxima) preguntasPara({ materia: proxima.materia.nombre }).then((ps) => setFalladas(ps.filter((p) => p.repasar).length)).catch(() => setFalladas(0));
  }, [proxima?.materia.nombre]);
  useEffect(() => {
    if (ultimaClase) cuentasDeClase(ultimaClase.id).then(setUltima).catch(() => setUltima(null));
    if (ultimaClase) cuestionarioDe(ultimaClase.id).then((c) => setConPreguntas(c.total > 0)).catch(() => setConPreguntas(false));
  }, [ultimaClase?.id]);

  const hoy = fechaDe(ahora);
  const clasesDeHoy = agenda.horarios.length ? countHoy(agenda, ahora) : 0;
  const saludo = clasesDeHoy === 0 ? "Hoy no tenés clases." : `Hoy tenés ${plural(clasesDeHoy, "clase", "clases")}.`;
  const fecha = ahora.toLocaleDateString("es-UY", { weekday: "long", day: "numeric", month: "long" }).replace(",", "");
  const lunes = lunesDe(ahora);

  // los próximos: la próxima clase y los eventos de hoy en adelante
  const proximos = [
    ...(proxima ? [{ clave: "clase", fecha: proxima.fecha, hora: proxima.horario.inicio, titulo: "Clase", materia: proxima.materia }] : []),
    ...agenda.eventos.filter((e) => e.fecha >= hoy).map((e) => ({
      clave: `e${e.id}`, fecha: e.fecha, hora: e.hora, titulo: e.titulo, materia: agenda.materias.find((m) => m.id === e.materia_id) ?? null, evento: e,
    })),
  ].sort((a, b) => (a.fecha + (a.hora ?? "")).localeCompare(b.fecha + (b.hora ?? ""))).slice(0, 4);
  const pendiente = agenda.pendientes[0];

  return (
    <>
      <div className="encabezado">
        <div>
          <div className="etiqueta">{fecha[0].toUpperCase() + fecha.slice(1)}</div>
          <h1>Hola. {saludo}</h1>
        </div>
        <button className="secundario" onClick={() => editar({ materia_id: null, tipo: "entrega", titulo: "", fecha: hoy, hora: null, detectada_id: null })}>
          + Agregar evento
        </button>
      </div>

      {proxima ? (
        <section className="tarjeta proxima">
          <div className="proxima-clase">
            <div className="etiqueta"><i className="cuadrado" style={{ background: proxima.materia.color }} />{enCurso ? "Clase de ahora" : "Próxima clase"}</div>
            <div className="nombre-proxima">{proxima.materia.nombre}</div>
            <div className="cuando">{cuandoEs(proxima, ahora)} · {nombreApp(appAudio)}</div>
            <button className="primario" disabled={enClase} onClick={() => iniciar(proxima.materia.nombre)}>
              <svg aria-hidden="true" width="13" height="13" viewBox="0 0 24 24" fill="currentColor"><polygon points="6 4 20 12 6 20 6 4" /></svg>
              {enClase ? "Hay una clase en curso" : "Iniciar sesión de clase"}
            </button>
          </div>
          <i className="divisor" />
          <div className="para-repasar">
            <div className="etiqueta">Para repasar antes de entrar</div>
            {repaso.length === 0 && falladas === 0 && <p className="ayuda">No marcaste nada en la última clase de {proxima.materia.nombre}.</p>}
            {falladas > 0 && (
              <button className="repaso" onClick={() => abrirCuestionario({ materia: proxima.materia.nombre })}>
                <IconoPregunta tam={18} />
                <span><b>{plural(falladas, "pregunta fallada", "preguntas falladas")}</b><small>Responderlas de nuevo</small></span>
              </button>
            )}
            {repaso.map((r) => (
              <button key={r.segundo} className={`repaso ${r.tipo}`} onClick={() => abrirClase(r.clase_id)}>
                {r.tipo === "importante" ? <IconoImportante tam={18} /> : <IconoRepasar tam={18} />}
                <span>
                  <b>{r.tema ?? `Minuto ${minuto(r.segundo)}`}</b>
                  <small>{r.tipo === "importante" ? "Marcado importante" : "Para repasar"} · min {minuto(r.segundo)}</small>
                </span>
              </button>
            ))}
          </div>
          <i className="divisor" />
          <div className="cuenta">
            <div className="etiqueta">{enCurso ? "Termina en" : "Empieza en"}</div>
            <div className="reloj-grande">{faltan(enCurso ? proxima.fin : proxima.inicio, ahora)}</div>
            <div className="ayuda">horas y minutos</div>
          </div>
        </section>
      ) : (
        <section className="tarjeta proxima vacia">
          <div>
            <h2>Cargá tu horario</h2>
            <p className="ayuda">Con el horario de cada materia, el panel te muestra la próxima clase y te avisa 10 minutos antes.</p>
          </div>
          <div className="botones">
            <button className="secundario" onClick={abrirHorarios}>Cargar horario</button>
            <button className="primario" disabled={enClase} onClick={() => iniciar(null)}>Iniciar sesión de clase</button>
          </div>
        </section>
      )}

      <div className="panel-abajo">
        <section className="tarjeta esta-semana">
          <div className="titulo-tarjeta">
            <h2>Esta semana</h2>
            <span className="ayuda">{lunes.getDate()} al {sumarDias(lunes, 6).getDate()} de {sumarDias(lunes, 6).toLocaleDateString("es-UY", { month: "long" })}</span>
          </div>
          <Semana agenda={agenda} lunes={lunes} alto={290} abrirEvento={(e) => editar({ ...e })} />
        </section>

        <div className="panel-derecha">
          {ultimaClase && (
            <section className="tarjeta ultima">
              <div className="fila-texto">
                <div className="etiqueta"><i className="cuadrado" style={{ background: agenda.materias.find((m) => m.nombre === ultimaClase.materia)?.color ?? "var(--neutro)" }} />
                  Última clase · {ultimaClase.materia || "Sin materia"}</div>
                <b>{ultima?.primero ?? nombreDeClase(ultimaClase.id)}</b>
                <small>{ultima ? `${plural(ultima.temas, "tema", "temas")} · ${plural(ultima.importantes, "importante", "importantes")}` : " "}</small>
              </div>
              <div className="botones">
                {conPreguntas && <button className="secundario" onClick={() => abrirCuestionario({ clase: ultimaClase.id })}>Tomar cuestionario</button>}
                <button className="secundario" onClick={() => abrirClase(ultimaClase.id)}>Abrir resumen</button>
              </div>
            </section>
          )}
          <section className="tarjeta proximos">
            <h2>Próximos eventos</h2>
            {proximos.length === 0 && <p className="ayuda">Nada cargado por ahora.</p>}
            {proximos.map((p) => {
              const dias = diasHasta(p.fecha, ahora);
              return (
                <button key={p.clave} className="evento-proximo" disabled={!("evento" in p)} onClick={() => "evento" in p && p.evento && editar({ ...p.evento })}>
                  <div className="cuantos">
                    <b>{dias === 0 ? "Hoy" : dias}</b>
                    <small>{dias === 0 ? (p.hora ?? "") : dias === 1 ? "día" : "días"}</small>
                  </div>
                  <span>
                    <b>{p.titulo}</b>
                    <small><i className="punto" style={{ background: p.materia?.color ?? "var(--neutro)" }} />{p.materia?.nombre ?? "Sin materia"}</small>
                  </span>
                </button>
              );
            })}
            {pendiente && (
              <Detectada fecha={pendiente} de={nombreDeClase(pendiente.clase_id)}
                agregar={() => editar({
                  materia_id: agenda.materias.find((m) => m.nombre === pendiente.materia)?.id ?? null,
                  tipo: pendiente.tipo, titulo: pendiente.titulo, fecha: pendiente.fecha, hora: pendiente.hora, detectada_id: pendiente.id,
                })}
                descartar={() => descartar(pendiente)} />
            )}
            {agenda.pendientes.length > 1 && <p className="ayuda">Y {plural(agenda.pendientes.length - 1, "fecha más", "fechas más")} en el calendario.</p>}
          </section>
        </div>
      </div>
    </>
  );
}

function countHoy(agenda: Agenda, ahora: Date) {
  const hoy = fechaDe(ahora);
  return agenda.horarios.filter((h) => {
    const d = ((ahora.getDay() + 6) % 7) + 1;
    return h.dia === d && hoy >= h.desde && hoy <= h.hasta && agenda.materias.some((m) => m.id === h.materia_id);
  }).length;
}

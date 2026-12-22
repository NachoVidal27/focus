// Calendario (H23 a H27): mes y semana, cargar un evento a mano y las fechas que se dijeron en clase.
// La grilla de la semana también la usa el panel de inicio.
import { useState, type CSSProperties } from "react";
import type { Evento, FechaDetectada, Horario, Materia, TipoEvento } from "./base";
import {
  aFecha, clasesEntre, DIAS_CORTOS, diasHasta, fechaDe, lunesDe, sumarDias, TIPOS, type Ocurrencia,
} from "./fechas";
import { CampoFecha, CampoHora } from "./Campos";
import { minuto } from "./formato";
import { IconoCerrar, IconoSeguir, IconoVolver } from "./Iconos";

export type Agenda = { materias: Materia[]; horarios: Horario[]; eventos: Evento[]; pendientes: FechaDetectada[] };

/** Un evento nuevo empieza así; el formulario completa lo que falta. */
export type Borrador = Omit<Evento, "id"> & { id?: number };
export const borradorVacio = (fecha = fechaDe(new Date())): Borrador =>
  ({ materia_id: null, tipo: "entrega", titulo: "", fecha, hora: null, detectada_id: null });

const colorDe = (agenda: Agenda, materiaId: number | null) =>
  agenda.materias.find((m) => m.id === materiaId)?.color ?? "var(--acento)";

/** La pastilla de color del mockup: fondo con el color de la materia y una raya a la izquierda. */
const pintar = (color: string): CSSProperties => ({ "--color": color } as CSSProperties);

const mesYAnio = (d: Date) => {
  const t = d.toLocaleDateString("es-UY", { month: "long", year: "numeric" }).replace(" de ", " ");
  return t[0].toUpperCase() + t.slice(1);
};

/** "viernes 26"; si es de otro mes, "viernes 8 de enero" */
const diaLargo = (fecha: string) => {
  const d = aFecha(fecha);
  const otroMes = d.getMonth() !== new Date().getMonth() || d.getFullYear() !== new Date().getFullYear();
  return d.toLocaleDateString("es-UY", { weekday: "long", day: "numeric", ...(otroMes ? { month: "long" } : {}) }).replace(",", "");
};

// ---------- semana (panel y calendario) ----------

type SemanaProps = { agenda: Agenda; lunes: Date; alto: number; abrirEvento?: (e: Evento) => void; nuevo?: (fecha: string) => void };

type Bloque = { clave: string; inicio: number; fin: number; color: string; titulo: string; detalle?: string; evento?: Evento };

/** Los que se pisan en horario van uno al lado del otro: a cada bloque le toca un carril de los que usa su grupo. */
function enCarriles(bloques: Bloque[]) {
  const ubicados: (Bloque & { carril: number; de: number })[] = [];
  let grupo: typeof ubicados = [];
  let ocupados: number[] = []; // hasta qué hora está ocupado cada carril del grupo
  const cerrarGrupo = () => {
    grupo.forEach((b) => { b.de = ocupados.length; });
    ubicados.push(...grupo);
    grupo = [];
    ocupados = [];
  };
  for (const b of [...bloques].sort((x, y) => x.inicio - y.inicio || y.fin - x.fin)) {
    if (ocupados.every((fin) => fin <= b.inicio)) cerrarGrupo();
    const libre = ocupados.findIndex((fin) => fin <= b.inicio);
    const carril = libre === -1 ? ocupados.length : libre;
    ocupados[carril] = b.fin;
    grupo.push({ ...b, carril, de: 1 });
  }
  cerrarGrupo();
  return ubicados;
}

/** Columnas por día, con las clases del horario como bloques y los eventos con hora en su lugar. */
export function Semana({ agenda, lunes, alto, abrirEvento, nuevo }: SemanaProps) {
  const domingo = sumarDias(lunes, 6);
  const clases = clasesEntre(agenda.horarios, agenda.materias, lunes, domingo);
  const eventos = agenda.eventos.filter((e) => e.fecha >= fechaDe(lunes) && e.fecha <= fechaDe(domingo));
  // las horas que se muestran: de la primera clase a la última, y como mínimo de 18 a 23
  const horas = [...clases.map((c) => c.inicio.getHours()), ...eventos.filter((e) => e.hora).map((e) => Number(e.hora!.slice(0, 2)))];
  const finales = [...clases.map((c) => Math.ceil(c.fin.getHours() + c.fin.getMinutes() / 60)), ...horas.map((h) => h + 1)];
  const desde = Math.min(18, ...horas);
  const hasta = Math.max(23, ...finales);
  const porHora = alto / (hasta - desde);
  const hoy = fechaDe(new Date());
  const altoDe = (b: Bloque) => Math.max(18, (b.fin - b.inicio) * porHora - 2);
  const enHoras = (d: Date) => d.getHours() + d.getMinutes() / 60;
  const bloquesDe = (fecha: string): Bloque[] => [
    ...clases.filter((c) => c.fecha === fecha).map((c) => ({
      clave: `c${c.horario.id}`, inicio: enHoras(c.inicio), fin: enHoras(c.fin), color: c.materia.color,
      titulo: c.materia.nombre, detalle: `${c.horario.inicio} a ${c.horario.fin}`,
    })),
    ...eventos.filter((e) => e.fecha === fecha && e.hora).map((e) => {
      const inicio = enHoras(aFecha(e.fecha, e.hora!));
      return { clave: `e${e.id}`, inicio, fin: inicio + 1, color: colorDe(agenda, e.materia_id), titulo: e.titulo, evento: e };
    }),
  ];

  return (
    <div className="semana">
      <div />
      {DIAS_CORTOS.map((nombre, i) => {
        const fecha = fechaDe(sumarDias(lunes, i));
        return (
          <div key={nombre} className="cabeza-dia">
            <span className={fecha === hoy ? "hoy" : undefined}>{sumarDias(lunes, i).getDate()}</span>{nombre}
          </div>
        );
      })}
      <div />
      {DIAS_CORTOS.map((nombre, i) => {
        const fecha = fechaDe(sumarDias(lunes, i));
        return (
          <div key={nombre} className="todo-el-dia">
            {eventos.filter((e) => e.fecha === fecha && !e.hora).map((e) => (
              <button key={e.id} className="pastilla-color" style={pintar(colorDe(agenda, e.materia_id))} onClick={() => abrirEvento?.(e)}>{e.titulo}</button>
            ))}
          </div>
        );
      })}
      <div className="horas" style={{ height: alto }}>
        {Array.from({ length: hasta - desde }, (_, i) => <span key={i} style={{ top: i * porHora - 7 }}>{desde + i}:00</span>)}
      </div>
      {DIAS_CORTOS.map((nombre, i) => {
        const fecha = fechaDe(sumarDias(lunes, i));
        return (
          <div key={nombre} className={`columna-dia${fecha === hoy ? " hoy" : ""}${fecha < hoy ? " pasado" : ""}`}
            style={{ height: alto, backgroundSize: `100% ${porHora}px` }}
            onDoubleClick={(ev) => ev.target === ev.currentTarget && nuevo?.(fecha)}>
            {enCarriles(bloquesDe(fecha)).map((b) => {
              const alto = altoDe(b);
              const props = {
                className: alto < 42 ? "bloque chico" : b.de > 1 ? "bloque angosto" : "bloque", // en el angosto no entra la hora
                title: b.detalle ? `${b.titulo}, ${b.detalle}` : b.titulo,
                style: {
                  ...pintar(b.color), top: (b.inicio - desde) * porHora + 1, height: alto,
                  left: `calc(${(b.carril / b.de) * 100}% + 3px)`, width: `calc(${100 / b.de}% - 6px)`,
                },
              };
              const { evento } = b;
              return evento
                ? <button key={b.clave} {...props} onClick={() => abrirEvento?.(evento)}><b>{b.titulo}</b></button>
                : <div key={b.clave} {...props}><b>{b.titulo}</b>{alto >= 42 && b.de === 1 && <small>{b.detalle}</small>}</div>;
            })}
          </div>
        );
      })}
    </div>
  );
}

// ---------- pantalla del calendario ----------

type Props = {
  agenda: Agenda;
  nombreDeClase: (claseId: number) => string; // "Base de Datos, hoy"
  diasAviso: number[];
  conTelegram: boolean;
  editar: (b: Borrador) => void;
  descartar: (f: FechaDetectada) => void;
  abrirHorarios: () => void;
};

export function Calendario({ agenda, nombreDeClase, diasAviso, conTelegram, editar, descartar, abrirHorarios }: Props) {
  const [modo, setModo] = useState<"mes" | "semana">("mes");
  const [foco, setFoco] = useState(new Date()); // un día del mes o de la semana que se ve
  const hoy = new Date();

  const mover = (n: number) =>
    setFoco(modo === "mes" ? new Date(foco.getFullYear(), foco.getMonth() + n, 1) : sumarDias(foco, 7 * n));
  const lunes = lunesDe(foco);
  const titulo = modo === "mes" ? mesYAnio(foco)
    : `${lunes.getDate()} al ${sumarDias(lunes, 6).getDate()} de ${sumarDias(lunes, 6).toLocaleDateString("es-UY", { month: "long" })}`;
  const proximos = agenda.eventos.filter((e) => diasHasta(e.fecha, hoy) >= 0).slice(0, 4);
  const abrir = (e: Evento) => editar({ ...e });

  return (
    <>
      <div className="encabezado">
        <div>
          <div className="etiqueta">Calendario</div>
          <h1>{titulo}</h1>
        </div>
        <div className="botones">
          <div className="segmentos" role="group" aria-label="Vista">
            <button aria-pressed={modo === "mes"} onClick={() => setModo("mes")}>Mes</button>
            <button aria-pressed={modo === "semana"} onClick={() => setModo("semana")}>Semana</button>
          </div>
          <button className="secundario icono" aria-label="Anterior" onClick={() => mover(-1)}><IconoVolver /></button>
          <button className="secundario" onClick={() => setFoco(new Date())}>Hoy</button>
          <button className="secundario icono" aria-label="Siguiente" onClick={() => mover(1)}><IconoSeguir /></button>
          <button className="primario chico" onClick={() => editar(borradorVacio())}>+ Agregar evento</button>
        </div>
      </div>

      <div className="calendario">
        <section className="tarjeta grilla-calendario">
          {modo === "mes"
            ? <Mes agenda={agenda} foco={foco} abrirEvento={abrir} nuevo={(fecha) => editar(borradorVacio(fecha))} />
            : <Semana agenda={agenda} lunes={lunes} alto={420} abrirEvento={abrir} nuevo={(fecha) => editar(borradorVacio(fecha))} />}
          {agenda.horarios.length === 0 && (
            <p className="ayuda">Todavía no cargaste tu horario. <button className="enlace" onClick={abrirHorarios}>Cargar horario</button></p>
          )}
        </section>

        <aside>
          {agenda.pendientes.map((f) => (
            <Detectada key={f.id} fecha={f} de={nombreDeClase(f.clase_id)}
              agregar={() => editar({
                materia_id: agenda.materias.find((m) => m.nombre === f.materia)?.id ?? null,
                tipo: f.tipo, titulo: f.titulo, fecha: f.fecha, hora: f.hora, detectada_id: f.id,
              })}
              descartar={() => descartar(f)} />
          ))}
          <section className="tarjeta recordatorios">
            <h2>Recordatorios</h2>
            {proximos.length === 0 && <p className="ayuda">No tenés entregas ni parciales cargados.</p>}
            {proximos.map((e) => (
              <button key={e.id} className="renglon-evento" onClick={() => abrir(e)}>
                <i className="cuadrado" style={{ background: colorDe(agenda, e.materia_id) }} />
                <span><b>{e.titulo}</b><small>{diaLargo(e.fecha)}{e.hora ? `, ${e.hora}` : ""}</small></span>
              </button>
            ))}
            <p className="ayuda pie-tarjeta">
              Te aviso {diasAviso.join(" y ")} {diasAviso.length === 1 && diasAviso[0] === 1 ? "día" : "días"} antes, y 10 minutos antes de
              cada clase, con una notificación de Windows.{conTelegram && " Los de entregas y parciales llegan también por Telegram."}
            </p>
          </section>
        </aside>
      </div>
    </>
  );
}

function Mes({ agenda, foco, abrirEvento, nuevo }: { agenda: Agenda; foco: Date; abrirEvento: (e: Evento) => void; nuevo: (fecha: string) => void }) {
  const primero = new Date(foco.getFullYear(), foco.getMonth(), 1);
  const inicio = lunesDe(primero);
  const semanas = Math.ceil((diasHasta(fechaDe(new Date(foco.getFullYear(), foco.getMonth() + 1, 0)), inicio) + 1) / 7);
  const dias = Array.from({ length: semanas * 7 }, (_, i) => sumarDias(inicio, i));
  const clases = clasesEntre(agenda.horarios, agenda.materias, dias[0], dias[dias.length - 1]);
  const hoy = fechaDe(new Date());

  return (
    <div className="mes" style={{ gridTemplateRows: `auto repeat(${semanas}, minmax(0, 1fr))` }}>
      {DIAS_CORTOS.map((d) => <span key={d} className="etiqueta">{d}</span>)}
      {dias.map((d) => {
        const fecha = fechaDe(d);
        const delMes = d.getMonth() === foco.getMonth();
        return (
          <div key={fecha} className={`celda${fecha === hoy ? " hoy" : ""}${delMes ? "" : " afuera"}`}
            onDoubleClick={(ev) => ev.target === ev.currentTarget && nuevo(fecha)}>
            <span className="numero-dia">{d.getDate()}</span>
            {clases.filter((c) => c.fecha === fecha).map((c: Ocurrencia) => (
              <span key={c.horario.id} className="pastilla-color" style={pintar(c.materia.color)}>{c.materia.nombre}</span>
            ))}
            {agenda.eventos.filter((e) => e.fecha === fecha).map((e) => (
              <button key={e.id} className="pastilla-color evento" style={pintar(colorDe(agenda, e.materia_id))} onClick={() => abrirEvento(e)}>
                {e.titulo}
              </button>
            ))}
          </div>
        );
      })}
    </div>
  );
}

/** La tarjeta "Detectado en clase" con Agregar y Descartar (H26). */
export function Detectada({ fecha, de, agregar, descartar }: { fecha: FechaDetectada; de: string; agregar: () => void; descartar: () => void }) {
  return (
    <section className="tarjeta detectada">
      <div className="etiqueta"><i />Detectado en clase</div>
      <b>{fecha.titulo} · {diaLargo(fecha.fecha)}</b>
      <p className="ayuda">“{fecha.cita.trim()}” {de}, min {minuto(fecha.inicio_s)}</p>
      <div className="botones">
        <button className="primario chico" onClick={agregar}>Agregar</button>
        <button className="secundario chico" onClick={descartar}>Descartar</button>
      </div>
    </section>
  );
}

// ---------- cargar o editar un evento ----------

type FormProps = { agenda: Agenda; borrador: Borrador; guardar: (b: Borrador) => void; borrar: (id: number) => void; cerrar: () => void };

export function FormEvento({ agenda, borrador, guardar, borrar, cerrar }: FormProps) {
  const [b, setB] = useState(borrador);
  const cambiar = (c: Partial<Borrador>) => setB({ ...b, ...c });
  const valido = b.titulo.trim() !== "" && /^\d{4}-\d{2}-\d{2}$/.test(b.fecha);

  return (
    <div className="velo" onMouseDown={(e) => e.target === e.currentTarget && cerrar()}>
      <form className="tarjeta dialogo" role="dialog" aria-labelledby="titulo-evento"
        onSubmit={(e) => { e.preventDefault(); if (valido) guardar({ ...b, titulo: b.titulo.trim() }); }}
        onKeyDown={(e) => e.key === "Escape" && cerrar()}>
        <div className="titulo-tarjeta">
          <h2 id="titulo-evento">{b.id ? "Editar evento" : b.detectada_id ? "Agregar fecha detectada" : "Agregar evento"}</h2>
          <button type="button" aria-label="Cerrar" onClick={cerrar}><IconoCerrar /></button>
        </div>
        <div className="segmentos" role="group" aria-label="Tipo">
          {(Object.keys(TIPOS) as TipoEvento[]).map((t) => (
            <button type="button" key={t} aria-pressed={b.tipo === t} onClick={() => cambiar({ tipo: t })}>{TIPOS[t]}</button>
          ))}
        </div>
        <label>
          <span className="nombre-campo">Qué es</span>
          <input className="campo" autoFocus placeholder={b.tipo === "parcial" ? "Primer parcial" : "Entrega TP3"} value={b.titulo}
            onChange={(e) => cambiar({ titulo: e.target.value })} />
        </label>
        <label>
          <span className="nombre-campo">Materia</span>
          <select className="campo" value={b.materia_id ?? ""} onChange={(e) => cambiar({ materia_id: e.target.value ? Number(e.target.value) : null })}>
            <option value="">Sin materia</option>
            {agenda.materias.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <div className="en-linea">
          <label>
            <span className="nombre-campo">Día</span>
            <CampoFecha valor={b.fecha} alCambiar={(fecha) => cambiar({ fecha })} />
          </label>
          <label>
            <span className="nombre-campo">Hora (opcional)</span>
            <CampoHora valor={b.hora ?? ""} alCambiar={(h) => cambiar({ hora: h || null })} />
          </label>
        </div>
        <div className="pie">
          {b.id && <button type="button" className="secundario peligro" onClick={() => borrar(b.id!)}>Borrar</button>}
          <span className="empuje" />
          <button type="button" className="secundario" onClick={cerrar}>Cancelar</button>
          <button className="primario chico" disabled={!valido}>Guardar</button>
        </div>
      </form>
    </div>
  );
}

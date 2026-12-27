// Configuración de las materias (nombre, color y horario del semestre) y de los recordatorios (decisión 0006).
// No está en el mockup: sigue el estilo de las otras tarjetas de Ajustes.
import { useState } from "react";
import {
  borrarHorario, borrarMateria, cambiarSemestre, COLORES, crearHorario, crearMateria, editarMateria, IDIOMAS, MAX_MATERIAS, type Horario, type Idioma,
  type Materia,
} from "./base";
import { DIAS, DIAS_CORTOS, fechaDe } from "./fechas";
import { CampoFecha, CampoHora } from "./Campos";
import { IconoCerrar } from "./Iconos";

type Props = { materias: Materia[]; horarios: Horario[]; semestre: string | undefined; cambio: () => void; error: (e: unknown) => void };

/** Si nunca se eligió, un semestre que arranca hoy y dura cuatro meses y medio. */
export function semestreDe(guardado: string | undefined) {
  if (guardado?.includes("/")) {
    const [desde, hasta] = guardado.split("/");
    return { desde, hasta };
  }
  const hoy = new Date();
  return { desde: fechaDe(hoy), hasta: fechaDe(new Date(hoy.getFullYear(), hoy.getMonth() + 4, hoy.getDate() + 15)) };
}

export function MateriasYHorarios({ materias, horarios, semestre, cambio, error }: Props) {
  const [nueva, setNueva] = useState("");
  const sem = semestreDe(semestre);
  const hacer = (f: () => Promise<unknown>) => f().then(cambio).catch(error);

  return (
    <section className="tarjeta materias-horarios" id="horarios">
      <div className="titulo-tarjeta">
        <h2>Materias y horarios</h2>
        <span className="ayuda">{materias.length} de {MAX_MATERIAS}</span>
      </div>
      <div className="en-linea semestre">
        <span className="nombre-campo">Semestre</span>
        <CampoFecha etiqueta="Primer día del semestre" valor={sem.desde} alCambiar={(d) => hacer(() => cambiarSemestre(d, sem.hasta))} />
        <span className="ayuda">al</span>
        <CampoFecha etiqueta="Último día del semestre" valor={sem.hasta} alCambiar={(d) => hacer(() => cambiarSemestre(sem.desde, d))} />
      </div>

      {materias.map((m) => (
        <FilaMateria key={m.id} materia={m} horarios={horarios.filter((h) => h.materia_id === m.id)} semestre={sem} hacer={hacer} />
      ))}

      {materias.length < MAX_MATERIAS && (
        <form className="en-linea" onSubmit={(e) => { e.preventDefault(); hacer(() => crearMateria(nueva.trim())).then(() => setNueva("")); }}>
          <input className="campo" placeholder="Nombre de la materia" aria-label="Nueva materia" value={nueva} onChange={(e) => setNueva(e.target.value)} />
          <button className="secundario" disabled={!nueva.trim()}>Agregar materia</button>
        </form>
      )}
    </section>
  );
}

type FilaProps = { materia: Materia; horarios: Horario[]; semestre: { desde: string; hasta: string }; hacer: (f: () => Promise<unknown>) => void };

function FilaMateria({ materia, horarios, semestre, hacer }: FilaProps) {
  const [nombre, setNombre] = useState(materia.nombre);
  const [dia, setDia] = useState(1);
  const [inicio, setInicio] = useState("19:00");
  const [fin, setFin] = useState("22:00");
  const [borrando, setBorrando] = useState(false);
  const [agregando, setAgregando] = useState(false);
  const siguienteColor = COLORES[(COLORES.indexOf(materia.color) + 1) % COLORES.length];
  const guardarNombre = () => nombre.trim() && nombre.trim() !== materia.nombre && hacer(() => editarMateria({ ...materia, nombre: nombre.trim() }, materia.nombre));

  return (
    <div className="fila-materia">
      <div className="en-linea">
        <button className="muestra-color" aria-label="Cambiar color" title="Cambiar color" style={{ background: materia.color }}
          onClick={() => hacer(() => editarMateria({ ...materia, color: siguienteColor }, materia.nombre))} />
        <input className="campo nombre-materia" aria-label="Nombre de la materia" value={nombre}
          onChange={(e) => setNombre(e.target.value)} onBlur={guardarNombre} onKeyDown={(e) => e.key === "Enter" && guardarNombre()} />
        <select className="campo idioma" aria-label={`Idioma de ${materia.nombre}`} title="Idioma en que se dicta: Whisper transcribe en ese idioma"
          value={materia.idioma} onChange={(e) => hacer(() => editarMateria({ ...materia, idioma: e.target.value as Idioma }, materia.nombre))}>
          {(Object.keys(IDIOMAS) as Idioma[]).map((i) => <option key={i} value={i}>{IDIOMAS[i]}</option>)}
        </select>
        {borrando ? (
          <>
            <button className="secundario chico peligro" onClick={() => hacer(() => borrarMateria(materia.id))}>Sí, quitarla</button>
            <button className="secundario chico" onClick={() => setBorrando(false)}>No</button>
          </>
        ) : (
          <button className="secundario chico" onClick={() => setBorrando(true)}>Quitar</button>
        )}
      </div>
      {borrando && <p className="ayuda">Sus clases grabadas quedan en la biblioteca y se borra su horario. Su material y su glosario se guardan: vuelven si la agregás con el mismo nombre.</p>}
      <div className="horarios">
        {horarios.map((h) => (
          <span key={h.id} className="chip horario">
            {DIAS_CORTOS[h.dia - 1]} {h.inicio} a {h.fin}
            <button aria-label={`Quitar ${DIAS[h.dia - 1]} de ${h.inicio} a ${h.fin}`} onClick={() => hacer(() => borrarHorario(h.id))}><IconoCerrar /></button>
          </span>
        ))}
        {!agregando && <button className="pastilla" onClick={() => setAgregando(true)}>+ Día de clase</button>}
      </div>
      {/* El formulario se abre aparte: día y horas en una fila que ocupa todo el ancho, y nada se sale de la tarjeta. */}
      {agregando && (
        <form className="agregar-horario" onSubmit={(e) => {
          e.preventDefault();
          if (inicio < fin) { hacer(() => crearHorario({ materia_id: materia.id, dia, inicio, fin, ...semestre })); setAgregando(false); }
        }}>
          <select className="campo" aria-label="Día" value={dia} onChange={(e) => setDia(Number(e.target.value))} autoFocus>
            {DIAS.map((d, i) => <option key={d} value={i + 1}>{d}</option>)}
          </select>
          <span className="ayuda">de</span>
          <CampoHora etiqueta="Empieza" valor={inicio} alCambiar={setInicio} />
          <span className="ayuda">a</span>
          <CampoHora etiqueta="Termina" valor={fin} alCambiar={setFin} />
          <button type="button" className="secundario chico cancelar" onClick={() => setAgregando(false)}>Cancelar</button>
          <button className="primario chico" disabled={!inicio || !(inicio < fin)}>Guardar</button>
        </form>
      )}
    </div>
  );
}

type AvisosProps = {
  dias: string;
  alCambiarDias: (texto: string) => void;
  conWindows: boolean | null; // null: no se pudo saber
  alCambiarWindows: (si: boolean) => void;
};

export function Recordatorios({ dias, alCambiarDias, conWindows, alCambiarWindows }: AvisosProps) {
  const [texto, setTexto] = useState(dias);
  return (
    <section className="tarjeta">
      <h2>Recordatorios</h2>
      <label className="renglon">
        <span className="fila-texto">
          <b>Avisarme antes de una entrega o parcial</b>
          <small>Días antes, separados por coma</small>
        </span>
        <input className="campo corto" value={texto} onChange={(e) => setTexto(e.target.value)} onBlur={() => alCambiarDias(texto)} />
      </label>
      <label className="renglon">
        <span className="fila-texto">
          <b>Arrancar Focus con Windows</b>
          <small>Queda en la bandeja, al lado del reloj, para avisarte aunque no lo abras</small>
        </span>
        <input type="checkbox" className="interruptor" checked={!!conWindows} disabled={conWindows === null}
          onChange={(e) => alCambiarWindows(e.target.checked)} />
      </label>
      <p className="ayuda">También te aviso 10 minutos antes de cada clase. Al cerrar la ventana, Focus sigue en la bandeja; para salir del todo, usá su menú ahí.</p>
    </section>
  );
}

// Biblioteca: las clases de una materia, los temas de una clase y el detalle de cada tema.
// Cada nivel se abre en la misma ventana, para que ninguna pantalla quede cargada.
import { useEffect, useRef, type ReactNode } from "react";
import { numeroDe, type CitaClase, type Clase, type Cuestionario, type Gasto, type Marca, type Materia, type Pausa, type Resumen, type Segmento, type Tema } from "./base";
import { dia, dolares, duracion, hora, mesActual, minuto, plural } from "./formato";
import { IconoBiblioteca, IconoImportante, IconoListo, IconoRepasar, IconoSeguir, IconoVolver } from "./Iconos";
import { contar, lineasDe, marcasEntre } from "./marcas";

export type Abierta = {
  clase: Clase;
  segmentos: Segmento[];
  marcas: Marca[];
  pausas: Pausa[];
  resumen: Resumen | null;
  temas: Tema[];
  cuestionario: Cuestionario;
};

export const contenidos = (temas: Tema[]) => temas.filter((t) => t.es_contenido);

/** El tema que se estaba dando en ese segundo. Si no era de estudio (un aviso, una charla), el más cercano. */
function temaEn(temas: Tema[], segundo: number) {
  const distancia = (t: Tema) => Math.max(t.inicio_s - segundo, segundo - (t.fin_s ?? Infinity), 0);
  // con igual distancia gana el último: donde termina un tema empieza el siguiente
  return temas.reduce<Tema | null>((mejor, t) => (mejor && distancia(mejor) < distancia(t) ? mejor : t), null);
}

/** Trae a la vista la primera fila marcada por el chat, si no se ve. */
function useMostrarCitada(clave: number | undefined) {
  const lista = useRef<HTMLUListElement>(null);
  useEffect(() => {
    if (clave !== undefined) lista.current?.querySelector(".citada")?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [clave]);
  return lista;
}

// ---------- lista de clases ----------

type ListaProps = {
  clases: Clase[];
  materias: Materia[];
  materia: string | null; // null = todas
  citas: CitaClase[]; // lo que está citando el chat
  abrir: (id: number) => void;
  iniciar: () => void;
};

export function ListaClases({ clases, materias, materia, citas, abrir, iniciar }: ListaProps) {
  const visibles = clases.filter((c) => materia === null || c.materia === materia);
  const citada = (id: number) => citas.some((c) => c.clase_id === id);
  const lista = useMostrarCitada(visibles.find((c) => citada(c.id))?.id);
  // en una materia, el título está arriba de las pestañas (Material.tsx)
  const titulo = materia === null && (
    <div>
      <div className="etiqueta">Biblioteca</div>
      <h1>Tus clases</h1>
    </div>
  );
  if (visibles.length === 0)
    return (
      <>
        {titulo}
        <section className="tarjeta estado">
          <div className="icono-estado"><IconoBiblioteca tam={26} /></div>
          <h2>Todavía no hay clases</h2>
          <p className="ayuda">Cuando grabes la primera, acá vas a ver la transcripción y el resumen por temas.</p>
          <button className="primario" onClick={iniciar}>Iniciar sesión de clase</button>
        </section>
      </>
    );
  return (
    <>
      {titulo}
      <div className="bajo-titulo">
        <p>{plural(visibles.length, "clase", "clases")}</p>
        <button className="primario" onClick={iniciar}>Iniciar sesión de clase</button>
      </div>
      <ul className="filas" ref={lista}>
        {visibles.map((c) => (
          <li key={c.id}>
            <button className={citada(c.id) ? "fila-tema citada" : "fila-tema"} onClick={() => abrir(c.id)}>
              <span className="cuadrado" style={{ background: materias.find((m) => m.nombre === c.materia)?.color ?? "var(--neutro)" }} />
              <span className="fila-texto">
                <b>{c.materia || "Sin materia"} · Clase {numeroDe(c, clases)}{" "}{citada(c.id) && <span className="chip citado">Citada</span>}</b>
                <small>{dia(c.inicio)}, {hora(c.inicio)}</small>
              </span>
              {c.estado === "grabando" && <span className="chip mal">Grabando</span>}
              {c.estado === "procesando" && <span className="chip">Procesando</span>}
              {c.estado === "error" && <span className="chip mal">Con error</span>}
              {c.duracion_s !== null && <span className="minuto">{duracion(c.duracion_s)}</span>}
              <IconoSeguir />
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}

// ---------- una clase ----------

type ClaseProps = {
  abierta: Abierta;
  numero: number;
  citas: CitaClase[]; // lo que está citando el chat
  progreso: number | null;
  esperaModelo: boolean; // falta bajar el que hace la transcripción final // porcentaje de la transcripción final, si se está haciendo ahora
  hayClave: boolean;
  gasto: Gasto | null;
  pedir: (express: boolean) => void;
  volver: () => void;
  abrirTema: (indice: number) => void;
  abrirTranscripcion: () => void;
  abrirConfiguracion: () => void;
  abrirCuestionario: () => void;
  pedirPreguntas: (mas: boolean) => void;
};

export function VistaClase(p: ClaseProps) {
  const { clase, temas, resumen, segmentos, marcas, cuestionario: preguntas } = p.abierta;
  const deEstudio = contenidos(temas);
  const otros = temas.filter((t) => !t.es_contenido);
  const listo = resumen?.estado === "listo";
  // si todavía faltan o fallaron algunos, igual mostramos los que ya se resumieron
  const mostrarTemas = listo || deEstudio.some((t) => t.resumen);
  const total = clase.duracion_s ?? segmentos[segmentos.length - 1]?.inicio_s ?? 0;
  const minutosCitados = new Map<number, number[]>(); // por tema
  for (const c of p.citas) {
    const tema = c.clase_id === clase.id && c.inicio_s !== null ? temaEn(deEstudio, c.inicio_s) : null;
    if (tema) minutosCitados.set(tema.id, [...(minutosCitados.get(tema.id) ?? []), c.inicio_s!]);
  }
  const lista = useMostrarCitada(deEstudio.find((t) => minutosCitados.has(t.id))?.id);
  const datos = [total > 0 && duracion(total), mostrarTemas && plural(deEstudio.length, "tema", "temas"), ...contar(marcas).map((c) => c.texto),
    preguntas.total > 0 && plural(preguntas.total, "pregunta", "preguntas"), preguntas.repasar > 0 && `${preguntas.repasar} para repasar`];
  return (
    <>
      <button className="volver" onClick={p.volver}><IconoVolver />{clase.materia || "Tus clases"}</button>
      <div className="encabezado-clase">
        <div>
          <div className="etiqueta">{clase.materia || "Sin materia"} · {dia(clase.inicio)}</div>
          <h1>Clase {p.numero}</h1>
          <p>{datos.filter(Boolean).join(" · ")}</p>
        </div>
        <div className="acciones-clase">
          {segmentos.length > 0 && <button className="secundario" onClick={p.abrirTranscripcion}>Transcripción</button>}
          {preguntas.total > 0 && <button className="primario" onClick={p.abrirCuestionario}>Tomar cuestionario</button>}
          <BotonPreguntas {...p} />
        </div>
      </div>
      <FallaPreguntas {...p} />

      {listo ? (
        <div className="completo" role="status">
          <IconoListo />
          <b>Resumen completo</b>
          <span>{dia(resumen.actualizado)}, {hora(resumen.actualizado)} · {dolares(resumen.usd)}</span>
        </div>
      ) : (
        <EstadoResumen {...p} />
      )}

      {(mostrarTemas || marcas.length > 0) && total > 0 && (
        <div>
          <div className="linea-tiempo" aria-hidden="true">
            {temas.length === 0 && <span />}
            {temas.map((t, i) => (
              <span key={t.id} style={{ flexGrow: Math.max(1, (temas[i + 1]?.inicio_s ?? total) - (i ? t.inicio_s : 0)) }} />
            ))}
            {marcas.map((m) => <i key={m.id} className={m.tipo} style={{ left: `${Math.min(100, (m.inicio_s / total) * 100)}%` }} />)}
          </div>
          <div className="extremos">
            <span>0:00</span>
            {marcas.length > 0 && (
              <span className="leyenda"><i className="importante" />Importante<i className="repasar" />Para repasar</span>
            )}
            <span>{minuto(total)}</span>
          </div>
        </div>
      )}
      {mostrarTemas && (
        <section>
          <h2>Temas de la clase</h2>
          <ul className="filas" ref={lista}>
            {deEstudio.map((t, i) => (
              <li key={t.id}>
                <button className={minutosCitados.has(t.id) ? "fila-tema citada" : "fila-tema"} onClick={() => p.abrirTema(i)}>
                  <span className="numero">{i + 1}</span>
                  <span className="fila-texto">
                    <b>
                      {t.titulo}{" "}
                      {minutosCitados.has(t.id) && <span className="chip citado">Citado · min {minutosCitados.get(t.id)!.map(minuto).join(", ")}</span>}
                    </b>
                    <small>{t.resumen?.idea_central ?? t.error ?? "Resumen pendiente"}</small>
                  </span>
                  {t.error && !t.resumen && <span className="chip mal">Sin resumen</span>}
                  <ChipsMarcas marcas={marcasEntre(marcas, t.inicio_s, t.fin_s)} />
                  <span className="minuto">{minuto(t.inicio_s)}</span>
                  <IconoSeguir />
                </button>
              </li>
            ))}
          </ul>
          {otros.length > 0 && (
            <p className="ayuda otros">
              No es materia de estudio: {otros.map((t) => `${t.titulo} (${minuto(t.inicio_s)})`).join(", ")}
            </p>
          )}
        </section>
      )}
    </>
  );
}

/** Crea las preguntas de la clase, pide más o reintenta lo que falló. */
function BotonPreguntas({ abierta: { cuestionario: c, temas }, hayClave, pedirPreguntas }: ClaseProps) {
  if (!hayClave || contenidos(temas).length === 0) return null; // salen de los temas: primero tienen que estar
  const fallo = c.estado === "frenado" || c.estado === "error";
  return (
    <button className="secundario" disabled={c.estado === "procesando"} onClick={() => pedirPreguntas(!fallo && c.estado !== null)}>
      {c.estado === "procesando" ? "Creando preguntas…" : fallo ? "Reintentar preguntas" : c.total > 0 ? "Generar más preguntas" : "Crear preguntas"}
    </button>
  );
}

/** Por qué faltan preguntas, si el tope las frenó o algo falló. */
function FallaPreguntas({ abierta: { cuestionario: c }, abrirConfiguracion }: ClaseProps) {
  if (c.estado !== "frenado" && c.estado !== "error") return null;
  return (
    <div className="falla-preguntas" role="status">
      <span>{c.estado === "frenado" ? "Preguntas frenadas: " : "No se pudieron crear todas las preguntas: "}{c.error}</span>
      {c.estado === "frenado" && <button className="secundario chico" onClick={abrirConfiguracion}>Ampliar tope</button>}
    </div>
  );
}

const ChipsMarcas = ({ marcas }: { marcas: Marca[] }) => (
  <>{contar(marcas).map((c) => <span key={c.tipo} className={`chip ${c.tipo}`}>{c.texto}</span>)}</>
);

/** Lo que se ve mientras el resumen no está: procesando, frenado por el tope, con error o sin pedir. */
function EstadoResumen({ abierta, progreso, esperaModelo, hayClave, gasto, pedir, abrirConfiguracion }: ClaseProps) {
  const { clase, resumen, temas } = abierta;
  const estado = resumen?.estado;

  if (clase.estado === "error")
    return (
      <section className="tarjeta estado">
        <h2>La transcripción final no se pudo hacer</h2>
        <p className="ayuda">El texto que se escribió durante la clase sigue guardado en Transcripción.</p>
      </section>
    );

  if (clase.estado === "procesando" && esperaModelo)
    return (
      <section className="tarjeta estado">
        <h2>La clase está guardada</h2>
        <p className="ayuda">Falta terminar de bajar el modelo que hace la transcripción final. Cuando esté, se procesa sola. Mientras tanto, en Transcripción está lo que se escribió en vivo.</p>
      </section>
    );

  if (clase.estado !== "lista" || estado === "procesando" || estado === "en_lote") {
    const transcripta = clase.estado === "lista";
    const conTemas = estado === "en_lote" || (estado === "procesando" && temas.length > 0);
    return (
      <section className="tarjeta estado">
        <h2>{transcripta ? "Preparando el resumen" : "Preparando la transcripción final"}</h2>
        <ol className="pasos">
          <Paso estado={transcripta ? "listo" : "ahora"}>
            {transcripta ? "Transcripción final lista" : `Transcripción final${progreso === null ? "" : ` · ${progreso}%`}`}
          </Paso>
          <Paso estado={conTemas ? "listo" : transcripta ? "ahora" : "falta"}>
            {conTemas ? `Temas identificados (${contenidos(temas).length})` : "Identificar los temas"}
          </Paso>
          <Paso estado={conTemas ? "ahora" : "falta"}>
            {estado === "en_lote" ? "Escribiendo el resumen · en cola, puede tardar unas horas" : "Escribir el resumen"}
          </Paso>
        </ol>
        {estado === "en_lote" && (
          <>
            <p className="ayuda">Podés cerrar Focus: lo va a buscar la próxima vez que lo abras. El express sale en el momento y cuesta el doble.</p>
            <button className="secundario" onClick={() => pedir(true)}>Ejecutar resumen express</button>
          </>
        )}
      </section>
    );
  }

  if (!hayClave)
    return (
      <section className="tarjeta estado">
        <h2>Falta la clave de Claude</h2>
        <p className="ayuda">Focus la necesita para armar los resúmenes. La transcripción funciona igual sin ella.</p>
        <button className="primario" onClick={abrirConfiguracion}>Cargar clave</button>
      </section>
    );

  if (estado === "frenado")
    return (
      <section className="tarjeta estado">
        <h2>Frenado por el tope de {gasto ? dolares(gasto.tope) : "gasto"} de {mesActual()}</h2>
        <div className="medidor lleno"><div style={{ width: "100%" }} /></div>
        <p>{resumen?.error}</p>
        <p className="ayuda">Las clases se siguen grabando y transcribiendo. Los resúmenes quedan en pausa hasta que amplíes el tope o empiece el mes que viene.</p>
        <div className="botones">
          <button className="primario" onClick={abrirConfiguracion}>Ampliar tope</button>
          <button className="secundario" onClick={() => pedir(false)}>Reintentar</button>
        </div>
      </section>
    );

  return (
    <section className="tarjeta estado">
      <h2>{estado === "error" ? "El resumen no se pudo completar" : "Esta clase todavía no tiene resumen"}</h2>
      {estado === "error" && <p className="texto-mal">{resumen?.error}</p>}
      <p className="ayuda">El normal puede tardar unas horas. El express sale en el momento y cuesta el doble.</p>
      <div className="botones">
        <button className="primario" onClick={() => pedir(false)}>{estado === "error" ? "Reintentar" : "Resumir"}</button>
        <button className="secundario" onClick={() => pedir(true)}>Ejecutar resumen express</button>
      </div>
    </section>
  );
}

function Paso({ estado, children }: { estado: "listo" | "ahora" | "falta"; children: ReactNode }) {
  return (
    <li className={`paso ${estado}`}>
      <span aria-hidden="true">{estado === "listo" && "✓"}</span>
      {children}
    </li>
  );
}

// ---------- un tema ----------

type TemaProps = { abierta: Abierta; numero: number; indice: number; volver: () => void; abrirTema: (indice: number) => void;
  abrirCuestionario: (temaId: number) => void };

export function VistaTema({ abierta, numero, indice, volver, abrirTema, abrirCuestionario }: TemaProps) {
  const temas = contenidos(abierta.temas);
  const t = temas[indice];
  if (!t) return null;
  const fin = t.fin_s ?? abierta.clase.duracion_s;
  const marcas = marcasEntre(abierta.marcas, t.inicio_s, t.fin_s);
  return (
    <>
      <div className="navegacion">
        <button className="volver" onClick={volver}><IconoVolver />{abierta.clase.materia || "Sin materia"} · Clase {numero}</button>
        <div>
          {abierta.cuestionario.total > 0 && <button className="pastilla" onClick={() => abrirCuestionario(t.id)}>Preguntas de este tema</button>}
          <button className="pastilla" disabled={indice === 0} onClick={() => abrirTema(indice - 1)}>← Anterior</button>
          <span>{indice + 1} de {temas.length}</span>
          <button className="pastilla" disabled={indice === temas.length - 1} onClick={() => abrirTema(indice + 1)}>Siguiente →</button>
        </div>
      </div>
      <div className="lectura">
        <div className="etiqueta-chips">
          <span className="etiqueta">Tema {indice + 1} · min {minuto(t.inicio_s)}{fin !== null && ` a ${minuto(fin)}`}</span>
          <ChipsMarcas marcas={marcas} />
        </div>
        <h1 className="titulo-tema">{t.titulo}</h1>
        {t.resumen ? <p className="idea">{t.resumen.idea_central}</p> : <p className="texto-mal">{t.error ?? "Resumen pendiente."}</p>}
      </div>
      {t.resumen && t.resumen.puntos.length > 0 && (
        <section className="tarjeta puntos">
          <h2>Puntos clave</h2>
          <ol>
            {t.resumen.puntos.map((p, i) => (
              <li key={i}>
                <span className="numero">{i + 1}</span>
                <div>
                  <p>{p.texto}</p>
                  {p.ejemplo && <div className="hundido"><b>Ejemplo de clase</b>{p.ejemplo}</div>}
                </div>
                <span className="minuto">min {minuto(p.inicio_s)}</span>
              </li>
            ))}
          </ol>
        </section>
      )}
      {marcas.length > 0 && (
        <section className="lectura">
          <h2>Lo que marcaste</h2>
          <ul className="filas">
            {marcas.map((m) => {
              const texto = lineasDe(m, abierta.segmentos).map((l) => abierta.segmentos[l].texto).join(" ");
              return (
                <li key={m.id} className={`fila-marca ${m.tipo}`}>
                  {m.tipo === "importante" ? <IconoImportante tam={16} lleno /> : <IconoRepasar tam={16} lleno />}
                  <p>{texto ? `“${texto}”` : "Sin texto en ese momento"}</p>
                  <span className="minuto">min {minuto(m.inicio_s)}</span>
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </>
  );
}

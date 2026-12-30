// La descarga de los modelos que corren en la PC (motor/modelos.py): la barra del wizard y la del menú.
import type { EstadoModelos } from "./PrimerUso";

// los nombres de las carpetas, iguales a los de motor/modelos.py
const CARPETAS = { chico: "openvino-small-int8", grande: "openvino-large-v3-turbo-int8" };

export const tieneModelo = (m: EstadoModelos | null, cual: keyof typeof CARPETAS) => m !== null && m.completos.includes(CARPETAS[cual]);

const mb = (bytes: number) => {
  const n = String(Math.floor(bytes / 1e6));
  return n.length > 3 ? `${n.slice(0, -3)}.${n.slice(-3)}` : n;
};
export const porcentaje = (m: EstadoModelos) => Math.floor((100 * m.hechos) / m.total);

type Props = { modelos: EstadoModelos | null; alReintentar: () => void; chica?: boolean };

/** chica: la del menú, para cuando se sale del wizard y todavía falta. Con todo descargado no se muestra nada. */
export function DescargaModelos({ modelos: m, alReintentar, chica }: Props) {
  if (m === null || m.estado === "listos") return null;
  const fallo = m.estado === "error";
  const titulo = m.estado === "error"
    ? { sin_internet: "Se cortó la descarga", sin_espacio: "Falta espacio en el disco", otro: "No pude bajar los modelos" }[m.codigo]
    : chica ? "Bajando modelos"
    : tieneModelo(m, "chico") ? "Ya podés transcribir. Falta el modelo de la versión final." : "Descargando los modelos";
  return (
    <div className={chica ? "descarga chica" : "descarga"} role={fallo ? "alert" : undefined}>
      <div className="titulo-descarga">
        <span className={fallo ? "texto-mal" : undefined}>{titulo}</span>
        <span>{chica ? `${porcentaje(m)}%` : `${mb(m.hechos)} de ${mb(m.total)} MB`}</span>
      </div>
      <div className="medidor" role="progressbar" aria-label="Descarga de los modelos" aria-valuenow={porcentaje(m)}>
        <div style={{ width: `${porcentaje(m)}%` }} />
      </div>
      {m.estado === "error" && (
        <>
          <p className="ayuda">{m.mensaje}</p>
          <button className="secundario chico" onClick={alReintentar}>Reintentar</button>
        </>
      )}
    </div>
  );
}

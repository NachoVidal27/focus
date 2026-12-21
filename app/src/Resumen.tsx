// El resumen de una clase: sus temas en orden y, dentro de cada uno, los puntos clave con su minuto.
import type { Resumen, Tema } from "./base";
import { dolares, fecha, minuto } from "./formato";

type Props = {
  resumen: Resumen | null;
  temas: Tema[];
  hayClave: boolean;
  pedir: (express: boolean) => void;
  abrirConfiguracion: () => void;
};

export function VistaResumen({ resumen, temas, hayClave, pedir, abrirConfiguracion }: Props) {
  const estado = resumen?.estado;
  const enCurso = estado === "procesando" || estado === "en_lote";
  return (
    <div className="resumen">
      {resumen?.estado === "listo" && (
        <div className="completo" role="status">
          <b>✓ Resumen completo</b>
          <span>{fecha(resumen.actualizado)} · {dolares(resumen.usd)}</span>
        </div>
      )}
      {!hayClave && estado !== "listo" ? (
        <div className="tarjeta">
          <p>Para armar resúmenes, Focus necesita tu clave de Claude.</p>
          <button className="primario" onClick={abrirConfiguracion}>Cargar clave</button>
        </div>
      ) : (
        estado !== "listo" && (
          <div className="tarjeta">
            {!estado && <p>Esta clase todavía no tiene resumen.</p>}
            {estado === "procesando" && <p>Armando el resumen…</p>}
            {estado === "en_lote" && (
              <p>
                El resumen está en camino. Suele tardar menos de una hora (como mucho, 24). Podés cerrar Focus: lo va a buscar la
                próxima vez que lo abras.
              </p>
            )}
            {(estado === "error" || estado === "frenado") && <p className="texto-peligro">{resumen?.error}</p>}
            <div className="fila">
              {!enCurso && <button className="primario" onClick={() => pedir(false)}>{estado ? "Reintentar" : "Resumir"}</button>}
              {estado !== "procesando" && (
                <button className="secundario" onClick={() => pedir(true)}>Ejecutar resumen express</button>
              )}
              {estado === "frenado" && <button className="secundario" onClick={abrirConfiguracion}>Ampliar el tope</button>}
            </div>
            {estado !== "procesando" && <p className="tenue">El express sale en el momento y cuesta el doble.</p>}
          </div>
        )
      )}

      {temas.map((t) =>
        t.es_contenido ? (
          <article key={t.id} className="tema">
            <h3>
              <span className="minuto">{minuto(t.inicio_s)}</span> {t.titulo}
            </h3>
            {t.resumen ? (
              <>
                <p>{t.resumen.idea_central}</p>
                <ul>
                  {t.resumen.puntos.map((p, i) => (
                    <li key={i}>
                      <span className="minuto">{minuto(p.inicio_s)}</span>
                      <div>
                        {p.texto}
                        {p.ejemplo && <p className="ejemplo"><b>Ejemplo:</b> {p.ejemplo}</p>}
                      </div>
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <p className="tenue">{t.error ?? "Resumen pendiente."}</p>
            )}
          </article>
        ) : (
          <p key={t.id} className="tenue">
            <span className="minuto">{minuto(t.inicio_s)}</span> {t.titulo} (no es materia de estudio)
          </p>
        ),
      )}
    </div>
  );
}

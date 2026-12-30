// La tarjeta de Telegram en Ajustes (decisión 0009). Conectar abre el bot con un código de un solo uso; el
// motor se queda mirando hasta que confirmás en Telegram y avisa. No está en el mockup: sigue a las otras tarjetas.
import { useState } from "react";
import { enviar, type EventoMotor } from "./motor";

export type EstadoTelegram = Omit<Extract<EventoMotor, { evento: "telegram" }>, "evento">;

export const HORA_PREGUNTA = "09:00"; // la misma que usa el motor si no se eligió otra
const HORAS = ["07:00", "08:00", "09:00", "10:00", "11:00", "12:00"];

type Props = { telegram: EstadoTelegram | null; hora: string; alCambiarHora: (hora: string) => void; error: (e: unknown) => void };

export function TarjetaTelegram({ telegram, hora, alCambiarHora, error }: Props) {
  const [quitando, setQuitando] = useState(false);
  const pedir = (accion: "conectar" | "desconectar") => enviar({ cmd: "telegram", accion }).catch(error);
  const estado = telegram?.estado;

  return (
    <section className="tarjeta">
      <div className="titulo-tarjeta">
        <h2>Telegram</h2>
        {estado === "conectado" && <span className="chip bien">Conectado</span>}
        {estado === "esperando" && <span className="chip">Esperando a Telegram…</span>}
      </div>
      <p className="ayuda">
        La mañana siguiente a cada clase te llega una pregunta por materia. También los recordatorios de entregas y parciales, aunque la PC
        esté apagada.
      </p>

      {estado === "no_disponible" && <p className="ayuda">Todavía no está publicado el bot de Focus. Los pasos están en nube/README.md.</p>}
      {estado === "sin_conectar" && <button className="primario" onClick={() => pedir("conectar")}>Conectar Telegram</button>}
      {estado === "esperando" && (
        <>
          <p className="ayuda">
            Se abrió Telegram en esta PC: tocá «Iniciar», fijate que el código sea este y tocá «Conectar». Si lo usás solo en el celular, buscá
            <b> @{telegram?.bot}</b> y mandale el código:
          </p>
          <div className="en-linea">
            <div className="campo codigo">{telegram?.codigo}</div>
            <button className="secundario" onClick={() => pedir("desconectar")}>Cancelar</button>
          </div>
        </>
      )}
      {estado === "conectado" && (
        <>
          <label className="renglon">
            <span className="fila-texto">
              <b>Hora de la pregunta</b>
              <small>Si ayer no tuviste clase, no llega nada</small>
            </span>
            <select className="campo" value={hora} onChange={(e) => alCambiarHora(e.target.value)}>
              {HORAS.map((h) => <option key={h} value={h}>{h}</option>)}
            </select>
          </label>
          <div className="renglon">
            <span className="fila-texto">
              <b>{quitando ? "¿Desconectar Telegram?" : "Tu cuenta"}</b>
              <small>{quitando ? "Se borra de la nube lo que esté pendiente" : "Dejás de recibir mensajes si la desconectás"}</small>
            </span>
            {quitando ? (
              <span className="en-linea confirmar">
                <button className="secundario chico peligro" onClick={() => { setQuitando(false); pedir("desconectar"); }}>Desconectar</button>
                <button className="secundario chico" onClick={() => setQuitando(false)}>No</button>
              </span>
            ) : (
              <button className="secundario chico" onClick={() => setQuitando(true)}>Desconectar</button>
            )}
          </div>
        </>
      )}
      {telegram?.mensaje && <p className="texto-mal" role="status">{telegram.mensaje}</p>}
      <p className="ayuda">A la nube suben solo esas preguntas y las fechas, nunca la transcripción. Se borran al terminar de usarse.</p>
    </section>
  );
}

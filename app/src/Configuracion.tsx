// Clave de Claude y tope de gasto. La clave va directo al motor, que la comprueba y la guarda en el
// Administrador de credenciales de Windows: nunca pasa por la base ni se vuelve a mostrar.
import { useState } from "react";
import { guardarTope, type Gasto } from "./base";
import { enviar } from "./motor";
import { dolares } from "./formato";

export type EstadoClave = { estado: "falta" | "guardada" | "rechazada" | "comprobando"; mensaje?: string };

type Props = {
  clave: EstadoClave;
  gasto: Gasto;
  alComprobar: () => void;
  alCambiarTope: () => void;
  cerrar: () => void;
};

export function Configuracion({ clave, gasto, alComprobar, alCambiarTope, cerrar }: Props) {
  const [valor, setValor] = useState("");
  const [tope, setTope] = useState(String(gasto.tope));
  const [aviso, setAviso] = useState<string | null>(null);

  async function guardarClave() {
    alComprobar();
    await enviar({ cmd: "clave", valor });
    setValor("");
  }

  async function cambiarTope() {
    const n = Number(tope.replace(",", "."));
    if (tope.trim() === "" || !Number.isFinite(n) || n < 0) {
      setAviso("Escribí un monto en dólares, por ejemplo 5.");
      return;
    }
    await guardarTope(n);
    setAviso("Tope guardado.");
    alCambiarTope();
  }

  return (
    <section className="tarjeta">
      <header className="encabezado">
        <h2>Configuración</h2>
        <button className="secundario" onClick={cerrar}>Volver</button>
      </header>

      <label>
        Clave de Claude
        <div className="fila">
          <input
            type="password"
            autoComplete="off"
            value={valor}
            onChange={(e) => setValor(e.target.value)}
            placeholder={clave.estado === "guardada" ? "Pegá otra para reemplazarla" : "sk-ant-…"}
          />
          <button className="primario" onClick={guardarClave} disabled={!valor.trim() || clave.estado === "comprobando"}>
            Guardar
          </button>
        </div>
      </label>
      {clave.estado === "guardada" && <p className="tenue">Hay una clave guardada en el almacén seguro de Windows.</p>}
      {clave.estado === "comprobando" && <p className="tenue">Comprobando la clave…</p>}
      {clave.estado === "rechazada" && <p className="texto-peligro">{clave.mensaje}</p>}
      {clave.estado === "falta" && (
        <p className="tenue">Se crea en platform.claude.com, en API keys. La cuenta necesita saldo cargado (mínimo US$ 5).</p>
      )}

      <label>
        Tope de gasto por mes (US$)
        <div className="fila">
          <input inputMode="decimal" value={tope} onChange={(e) => setTope(e.target.value)} />
          <button className="secundario" onClick={cambiarTope}>Guardar</button>
        </div>
      </label>
      {aviso && <p className="tenue">{aviso}</p>}
      <p className="tenue">
        Este mes: {dolares(gasto.gastado)} de {dolares(gasto.tope)}
        {gasto.reservado > 0 && `, más ${dolares(gasto.reservado)} reservados para resúmenes en camino`}.
      </p>
    </section>
  );
}

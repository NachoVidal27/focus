// La barra de título del mockup. Reemplaza a la de Windows para que el vidrio llegue hasta arriba.
// "data-tauri-drag-region" es lo que permite arrastrar la ventana y maximizarla con doble clic.
import { getCurrentWindow } from "@tauri-apps/api/window";

/** Durante una clase la X no cierra: cortaría la grabación. Minimiza, y queda la botonera. */
export function BarraVentana({ enClase }: { enClase: boolean }) {
  const ventana = getCurrentWindow();
  return (
    <header className="barra-ventana" data-tauri-drag-region>
      <div className="marca"><span />Focus</div>
      <div className="controles">
        <button aria-label="Minimizar" onClick={() => ventana.minimize()}>
          <svg aria-hidden="true" width="10" height="10"><path d="M0 5h10" stroke="currentColor" /></svg>
        </button>
        <button aria-label="Maximizar o restaurar" onClick={() => ventana.toggleMaximize()}>
          <svg aria-hidden="true" width="10" height="10"><rect x="0.5" y="0.5" width="9" height="9" fill="none" stroke="currentColor" /></svg>
        </button>
        <button aria-label={enClase ? "Minimizar a la botonera" : "Cerrar"} title={enClase ? "La clase sigue: queda la botonera" : undefined}
          className="cerrar-ventana" onClick={() => (enClase ? ventana.minimize() : ventana.close())}>
          <svg aria-hidden="true" width="10" height="10"><path d="M0 0l10 10M10 0L0 10" stroke="currentColor" /></svg>
        </button>
      </div>
    </header>
  );
}

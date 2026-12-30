// Se una pagina si interrompe per un errore, il resto del sito resta usabile e l'utente sa che cosa fare.
import { Component, type ReactNode } from "react";

export class Riparo extends Component<{ children: ReactNode }, { rotto: boolean }> {
  override state = { rotto: false };
  static getDerivedStateFromError = () => ({ rotto: true });
  override render() {
    if (!this.state.rotto) return this.props.children;
    return (
      <section className="pagina">
        <div className="foglio vuoto" role="alert">
          <p>Questa pagina si è interrotta per un errore. I dati e le decisioni già presi sono salvati.</p>
          <button type="button" className="principale" onClick={() => window.location.reload()}>Ricarica la pagina</button>
        </div>
      </section>
    );
  }
}

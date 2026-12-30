// Avviso prima della scadenza della sessione: chi sta lavorando la prolunga con un clic (RNF-SEC-03).
import { useEffect, useState } from "react";
import { token } from "../api";
import { useSessione } from "../sessione";

const PREAVVISO = 120;   // secondi

export function Scadenza() {
  const { rinnova } = useSessione();
  const [restano, setRestano] = useState(token.restano);
  const [inCorso, setInCorso] = useState(false);
  useEffect(() => {
    const giro = setInterval(() => setRestano(token.restano()), 5000);
    return () => clearInterval(giro);
  }, []);
  if (restano > PREAVVISO || restano <= 0) return null;
  async function prolunga() {
    setInCorso(true);
    await rinnova().catch(() => {});   // se la sessione è già finita compare la pagina di accesso
    setRestano(token.restano());
    setInCorso(false);
  }
  return (
    <div className="scadenza" role="status">
      <p>La sessione scade tra {restano > 60 ? "2 minuti" : "meno di un minuto"}. Le decisioni prese sono già salvate.</p>
      <button type="button" disabled={inCorso} onClick={prolunga}>Continua a lavorare</button>
    </div>
  );
}

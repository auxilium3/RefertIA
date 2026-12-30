import { useState, type FormEvent } from "react";
import { CampoPassword } from "../componenti/CampoPassword";
import { useSessione } from "../sessione";
import { useTitolo } from "../uso";

// Un referto inventato: scegliendo una riga della sintesi si accende la frase da cui proviene.
const FRASI = [
  "Fegato di dimensioni regolari.", "Non si apprezzano lesioni focali epatiche.", "Colecisti distesa, con piccolo calcolo di 6 mm.",
  "Rene sinistro nei limiti.", "Si consiglia controllo ecografico a 6 mesi.",
];
const RIGHE = [
  { testo: "Assente: lesioni focali epatiche", frase: 1 }, { testo: "Presente: calcolo di 6 mm, colecisti", frase: 2 },
  { testo: "Follow-up: controllo ecografico a 6 mesi", frase: 4 },
];

function Dimostrazione() {
  const [scelta, setScelta] = useState(0);
  return (
    <div className="dimostrazione">
      <div>
        <h2>Sintesi</h2>
        <ul>
          {RIGHE.map((r, i) => (
            <li key={r.frase}><button type="button" aria-pressed={i === scelta} onClick={() => setScelta(i)}>{r.testo}</button></li>
          ))}
        </ul>
      </div>
      <div className="dimostrazione-referto">
        <h2>Referto</h2>
        <p>
          {FRASI.map((f, i) => i === RIGHE[scelta]!.frase
            ? <span key={`${i}-${scelta}`}><mark className="passata">{f}</mark> </span> : <span key={i}>{f} </span>)}
        </p>
      </div>
    </div>
  );
}

export function Accesso() {
  const { accedi, avviso } = useSessione();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  useTitolo("Accedi");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);

  async function invia(e: FormEvent) {
    e.preventDefault();
    setInCorso(true);
    try {
      await accedi(username.trim(), password);
    } catch (x) {
      setErrore((x as Error).message);
      setInCorso(false);
    }
  }
  return (
    <main className="accesso">
      <section className="presentazione" aria-label="Che cosa fa RefertIA">
        <p className="marchio"><img src="/icona.svg" alt="" width="32" height="32" /> RefertIA</p>
        <h1>La sintesi dei referti che puoi controllare riga per riga.</h1>
        <Dimostrazione />
        <p>Scegli una riga della sintesi: si accende la frase del referto da cui viene.</p>
      </section>
      <div className="lato-accesso">
        <form onSubmit={invia} className="modulo-accesso">
          <h2>Accedi</h2>
          {avviso && <p className="avviso" role="status">{avviso}</p>}
          <label>Nome utente<input autoFocus required autoComplete="username" autoCapitalize="none" spellCheck={false} value={username} onChange={(e) => setUsername(e.target.value)} /></label>
          <CampoPassword etichetta="Password" autoComplete="current-password" valore={password} onCambia={setPassword} />
          {errore && <p className="errore" role="alert">{errore}</p>}
          <button type="submit" className="principale" disabled={inCorso}>{inCorso ? "Accesso in corso…" : "Accedi"}</button>
        </form>
      </div>
    </main>
  );
}

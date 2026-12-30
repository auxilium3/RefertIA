// Elimina un paziente dagli elenchi. Referti e sintesi restano nell'archivio e si possono ripristinare (RF-PAZ-03).
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { dataOra } from "../formato";
import type { Paziente, PazienteEliminato } from "../tipi";
import { useRisorsa } from "../uso";
import { Dialogo } from "./Dialogo";
import { Icona } from "./Icona";

const MOTIVI = ["Inserito per errore", "È un doppione", "Altro"];

export function EliminaPaziente({ paziente, onChiudi, onEliminato }: { paziente: Paziente; onChiudi: () => void; onEliminato: () => void }) {
  const [motivo, setMotivo] = useState(MOTIVI[0]!);
  const [altro, setAltro] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  async function invia(e: FormEvent) {
    e.preventDefault();
    setInCorso(true);
    try {
      await api.post(`/anagrafica/${paziente.id}/eliminazione`, { motivo: motivo === "Altro" ? altro : motivo });
      onEliminato();
    } catch (x) {
      setErrore((x as Error).message);
      setInCorso(false);
    }
  }
  return (
    <Dialogo titolo="Eliminare questo paziente?" onChiudi={onChiudi}>
      <form onSubmit={invia}>
        <p><strong>{paziente.cognome} {paziente.nome}</strong><small className="secondario">{paziente.codice_fiscale}</small></p>
        <p>Esce dall'elenco insieme ai suoi referti e alla sintesi. Potrai ripristinarlo in fondo all'elenco dei pazienti.</p>
        <fieldset className="motivi">
          <legend>Perché lo elimini?</legend>
          {MOTIVI.map((m) => (
            <label key={m}><input type="radio" name="motivo" checked={motivo === m} onChange={() => setMotivo(m)} />{m}</label>
          ))}
        </fieldset>
        {motivo === "Altro" && <label>Scrivi il motivo<input required autoFocus minLength={3} maxLength={500} value={altro} onChange={(e) => setAltro(e.target.value)} /></label>}
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="submit" className="pericolo" disabled={inCorso}>Elimina il paziente</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </form>
    </Dialogo>
  );
}

/** In fondo all'elenco: chi è stato eliminato, quando e perché, con il pulsante per ripristinarlo. */
export function PazientiEliminati({ onRipristinato }: { onRipristinato: (p: Paziente) => void }) {
  const { dati, ricarica } = useRisorsa<PazienteEliminato[]>("/anagrafica/eliminati");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  async function ripristina(p: Paziente) {
    setInCorso(true);
    try {
      await api.post(`/anagrafica/${p.id}/ripristino`);
      setErrore(null);
      await ricarica();
      onRipristinato(p);
    } catch (x) {
      setErrore((x as Error).message);
    } finally {
      setInCorso(false);
    }
  }
  if (!dati?.length) return null;
  return (
    <details className="foglio tolti">
      <summary>Pazienti eliminati <span className="quanti">{dati.length}</span></summary>
      {errore && <p className="errore" role="alert">{errore}</p>}
      <ul className="elenco-pazienti anagrafica">
        {dati.map((p) => (
          <li key={p.id}>
            <span className="iniziali" aria-hidden="true"><Icona nome="cestino" /></span>
            <span className="chi-e"><strong>{p.cognome} {p.nome}</strong>
              <span className="secondario">{p.codice_fiscale}. Eliminato il {dataOra(p.eliminato_il)}. Motivo: {p.motivo}</span></span>
            <button type="button" className="discreto" disabled={inCorso} onClick={() => ripristina(p)}>
              <Icona nome="ripeti" misura={18} />Ripristina<span className="nascosto"> {p.cognome} {p.nome}</span>
            </button>
          </li>
        ))}
      </ul>
    </details>
  );
}

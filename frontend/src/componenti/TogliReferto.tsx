// Toglie dal fascicolo un referto caricato per errore. Il file originale non viene cancellato (RF-IMP-06).
import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Referto } from "../tipi";
import { Dialogo } from "./Dialogo";
import { nomeReferto } from "./Estratto";

const MOTIVI = ["Ho caricato il file sbagliato", "È di un altro paziente", "È un doppione", "Altro"];

export function TogliReferto({ pazienteId, referto, onChiudi, onTolto }: { pazienteId: string; referto: Referto; onChiudi: () => void; onTolto: () => void }) {
  const [motivo, setMotivo] = useState(MOTIVI[0]!);
  const [altro, setAltro] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  async function invia(e: FormEvent) {
    e.preventDefault();
    setInCorso(true);
    try {
      await api.post(`/pazienti/${pazienteId}/referti/${referto.id}/esclusione`, { motivo: motivo === "Altro" ? altro : motivo });
      onTolto();
    } catch (x) {
      setErrore((x as Error).message);
      setInCorso(false);
    }
  }
  return (
    <Dialogo titolo="Togliere questo referto?" onChiudi={onChiudi}>
      <form onSubmit={invia}>
        <p><strong>{nomeReferto(referto)}</strong><small className="secondario">{referto.nome_file}</small></p>
        <p>I suoi dati escono dalla sintesi, che viene ricomposta e va rivista di nuovo. Potrai ripristinarlo.</p>
        <fieldset className="motivi">
          <legend>Perché lo togli?</legend>
          {MOTIVI.map((m) => (
            <label key={m}><input type="radio" name="motivo" checked={motivo === m} onChange={() => setMotivo(m)} />{m}</label>
          ))}
        </fieldset>
        {motivo === "Altro" && <label>Scrivi il motivo<input required autoFocus minLength={3} maxLength={500} value={altro} onChange={(e) => setAltro(e.target.value)} /></label>}
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="submit" className="pericolo" disabled={inCorso}>Togli il referto</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </form>
    </Dialogo>
  );
}

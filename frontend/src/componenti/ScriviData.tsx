// La data dell'esame che il file non riporta, scritta dal medico. Poi il referto viene letto di nuovo (RF-IMP-08).
import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { Referto } from "../tipi";
import { Dialogo } from "./Dialogo";

export function ScriviData({ pazienteId, nascita, referto, onChiudi, onScritta }: {
  pazienteId: string; nascita: string; referto: Referto; onChiudi: () => void; onScritta: () => void;
}) {
  const [giorno, setGiorno] = useState("");
  const [esame, setEsame] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const oggi = new Date().toLocaleDateString("sv-SE");   // formato AAAA-MM-GG

  async function invia(e: FormEvent) {
    e.preventDefault();
    setInCorso(true);
    try {
      await api.post(`/pazienti/${pazienteId}/referti/${referto.id}/data-esame`, { data_esame: giorno, esame: esame || null });
      onScritta();
    } catch (x) {
      setErrore((x as Error).message);
      setInCorso(false);
    }
  }
  return (
    <Dialogo titolo="Quando è stato fatto l'esame?" onChiudi={onChiudi}>
      <form onSubmit={invia}>
        <p><strong>{referto.nome_file}</strong></p>
        <p>Nel testo del file non c'è nessuna data. Scrivi quella giusta e il referto verrà letto.</p>
        <div className="modulo">
          <label>Data dell'esame<input required autoFocus type="date" min={nascita} max={oggi} value={giorno} onChange={(e) => setGiorno(e.target.value)} /></label>
          {!referto.esame && <label>Tipo di esame (facoltativo)<input maxLength={200} placeholder="Per esempio TC addome" value={esame} onChange={(e) => setEsame(e.target.value)} /></label>}
        </div>
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="submit" className="principale" disabled={inCorso}>Salva e leggi il referto</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </form>
    </Dialogo>
  );
}

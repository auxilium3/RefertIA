// Registrazione di un paziente e correzione dei suoi dati: per il medico e per l'amministratore (RF-PAZ-01, RF-PAZ-02).
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { codiceDiProva } from "../codice";
import type { Paziente } from "../tipi";
import { Dialogo } from "./Dialogo";

/** Con `paziente` il modulo modifica i dati esistenti invece di aggiungere un paziente. */
export function NuovoPaziente({ paziente, onChiudi, onCreato }: { paziente?: Paziente; onChiudi: () => void; onCreato: (p: Paziente) => void }) {
  const [nome, setNome] = useState(paziente?.nome ?? "");
  const [cognome, setCognome] = useState(paziente?.cognome ?? "");
  const [nascita, setNascita] = useState(paziente?.data_nascita ?? "");
  const [codice, setCodice] = useState(paziente?.codice_fiscale ?? "");
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const oggi = new Date().toLocaleDateString("sv-SE");   // formato AAAA-MM-GG

  async function invia(e: FormEvent) {
    e.preventDefault();
    setInCorso(true);
    try {
      const dati = { nome, cognome, codice_fiscale: codice, data_nascita: nascita };
      onCreato(paziente ? await api.patch<Paziente>(`/anagrafica/${paziente.id}`, dati) : await api.post<Paziente>("/anagrafica", dati));
    } catch (x) {
      setErrore((x as Error).message);
      setInCorso(false);
    }
  }
  return (
    <Dialogo titolo={paziente ? "Modifica i dati del paziente" : "Nuovo paziente"} onChiudi={onChiudi}>
      <form onSubmit={invia}>
        <p className="secondario">{paziente ? "I referti già importati vengono confrontati con i nuovi dati." : "Prototipo didattico: usare solo persone inventate."}</p>
        <div className="modulo">
          <label>Cognome<input required autoFocus maxLength={80} autoComplete="off" value={cognome} onChange={(e) => setCognome(e.target.value)} /></label>
          <label>Nome<input required maxLength={80} autoComplete="off" value={nome} onChange={(e) => setNome(e.target.value)} /></label>
          <label>Data di nascita<input required type="date" min="1900-01-01" max={oggi} value={nascita} onChange={(e) => setNascita(e.target.value)} /></label>
          <label>Codice fiscale
            <input required minLength={16} maxLength={16} autoComplete="off" className="codice" value={codice} onChange={(e) => setCodice(e.target.value.toUpperCase())} />
          </label>
        </div>
        <p className="suggerimento-modulo">
          <button type="button" className="testuale" disabled={!nome.trim() || !cognome.trim() || !nascita}
            onClick={() => setCodice(codiceDiProva(cognome, nome, nascita))}>Genera un codice di prova</button>
          <span className="secondario">Nei referti va scritto lo stesso codice, altrimenti non vengono letti.</span>
        </p>
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="submit" className="principale" disabled={inCorso}>{paziente ? "Salva le modifiche" : "Aggiungi il paziente"}</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </form>
    </Dialogo>
  );
}

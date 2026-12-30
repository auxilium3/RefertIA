// Ognuno sceglie la propria password; chi la dimentica la chiede all'amministratore (RF-AUT-05).
import { useState, type FormEvent } from "react";
import { useSessione } from "../sessione";
import { CampoPassword } from "./CampoPassword";
import { Dialogo } from "./Dialogo";

export function CambiaPassword({ onChiudi }: { onChiudi: () => void }) {
  const { cambiaPassword } = useSessione();
  const [attuale, setAttuale] = useState("");
  const [nuova, setNuova] = useState("");
  const [ripetuta, setRipetuta] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  const [fatto, setFatto] = useState(false);
  const [inCorso, setInCorso] = useState(false);
  async function invia(e: FormEvent) {
    e.preventDefault();
    if (nuova !== ripetuta) return setErrore("Le due password nuove sono diverse.");
    setInCorso(true);
    setErrore(null);
    try {
      await cambiaPassword(attuale, nuova);
      setFatto(true);
    } catch (x) {
      setErrore((x as Error).message);
    } finally {
      setInCorso(false);
    }
  }
  return (
    <Dialogo titolo="Cambia password" onChiudi={onChiudi}>
      {fatto ? (
        <div className="esito-dialogo">
          <p className="conferma" role="status">Password cambiata. Le altre sessioni aperte con questo account si sono chiuse.</p>
          <button type="button" className="principale" onClick={onChiudi}>Chiudi</button>
        </div>
      ) : (
        <form onSubmit={invia}>
          <CampoPassword etichetta="Password attuale" autoComplete="current-password" autoFocus valore={attuale} onCambia={setAttuale} />
          <CampoPassword etichetta="Password nuova" autoComplete="new-password" minLength={10} valore={nuova} onCambia={setNuova}
            aiuto="Almeno 10 caratteri, di cui 5 diversi, senza il nome utente." />
          <CampoPassword etichetta="Ripeti la password nuova" autoComplete="new-password" minLength={10} valore={ripetuta} onCambia={setRipetuta} />
          {errore && <p className="errore" role="alert">{errore}</p>}
          <div className="azioni">
            <button type="submit" className="principale" disabled={inCorso}>Cambia password</button>
            <button type="button" onClick={onChiudi}>Annulla</button>
          </div>
        </form>
      )}
    </Dialogo>
  );
}

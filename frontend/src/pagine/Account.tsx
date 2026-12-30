// Creazione e disattivazione degli account e nuove password (RF-AUT-03, RF-AUT-04, RF-AUT-05).
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { CampoPassword } from "../componenti/CampoPassword";
import { Dialogo } from "../componenti/Dialogo";
import { Icona } from "../componenti/Icona";
import { Intestazione } from "../componenti/Intestazione";
import { NOMI_RUOLO } from "../formato";
import { useSessione } from "../sessione";
import type { Ruolo, Utente } from "../tipi";
import { useRisorsa } from "../uso";

const COMPITI: Record<Ruolo, string> = {
  MEDICO: "Aggiunge pazienti, importa i referti, rivede e conferma le sintesi.",
  RESPONSABILE_CLINICO: "Decide le soglie dei valori critici e consulta il registro. Non apre i fascicoli dei pazienti.",
  AMMINISTRATORE: "Gestisce account e anagrafica dei pazienti. Non vede referti e sintesi.",
};

export function Account() {
  const { utente: io } = useSessione();
  const { dati: account, errore, ricarica } = useRisorsa<Utente[]>("/utenti");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [ruolo, setRuolo] = useState<Ruolo | "">("");
  const [nuovo, setNuovo] = useState(false);
  const [daReimpostare, setDaReimpostare] = useState<Utente | null>(null);
  const [erroreModulo, setErroreModulo] = useState<string | null>(null);
  const [messaggio, setMessaggio] = useState<{ testo: string; errore?: boolean } | null>(null);

  async function esegui(azione: () => Promise<string>) {
    try {
      setMessaggio({ testo: await azione() });
      await ricarica();
    } catch (e) {
      setMessaggio({ testo: (e as Error).message, errore: true });
    }
  }
  async function crea(e: FormEvent) {
    e.preventDefault();
    try {
      await api.post("/utenti", { username: username.trim(), password, ruolo });
      setMessaggio({ testo: `Account ${username.trim()} creato.` });
      setUsername(""); setPassword(""); setRuolo(""); setErroreModulo(null); setNuovo(false);
      await ricarica();
    } catch (x) {
      setErroreModulo((x as Error).message);
    }
  }
  const cambia = (u: Utente) => esegui(async () => {
    await api.patch(`/utenti/${u.id}`, { attivo: !u.attivo });
    return `Account ${u.username} ${u.attivo ? "disattivato: non può più accedere" : "riattivato"}.`;
  });
  return (
    <>
      <Intestazione titolo="Account" sotto="Chi può entrare in RefertIA e che cosa può fare."
        azioni={<button type="button" className="principale" onClick={() => setNuovo(true)}><Icona nome="nuovo" />Nuovo account</button>} />
      <section className="pagina">
        {messaggio && <p className={messaggio.errore ? "errore" : "conferma"} role="status">{messaggio.testo}</p>}
        {errore && <p className="errore" role="alert">{errore}</p>}
        {account && (
          <div className="foglio">
            <table className="elenco impilabile">
              <thead><tr><th>Nome utente</th><th>Ruolo</th><th>Stato</th><th><span className="nascosto">Azioni</span></th></tr></thead>
              <tbody>
                {account.map((u) => (
                  <tr key={u.id}>
                    <td><strong>{u.username}</strong>{u.id === io?.id && <span className="secondario"> (tu)</span>}</td>
                    <td data-nome="Ruolo">{NOMI_RUOLO[u.ruolo]}<small className="secondario">{COMPITI[u.ruolo]}</small></td>
                    <td data-nome="Stato"><span className={`etichetta ${u.attivo ? "bene" : "neutro"}`}>{u.attivo ? "attivo" : "disattivato"}</span></td>
                    <td>
                      {u.id !== io?.id && (
                        <span className="azioni in-riga">
                          <button type="button" onClick={() => cambia(u)}>{u.attivo ? "Disattiva" : "Riattiva"}</button>
                          <button type="button" className="testuale" onClick={() => setDaReimpostare(u)}>Nuova password<span className="nascosto"> per {u.username}</span></button>
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      {nuovo && (
        <Dialogo titolo="Nuovo account" onChiudi={() => setNuovo(false)}>
          <form onSubmit={crea}>
            <label>Nome utente<input required autoFocus pattern="[a-z0-9][a-z0-9._\-]{2,79}" autoCapitalize="none" title="Lettere minuscole, numeri, punto o trattino" autoComplete="off" value={username} onChange={(e) => setUsername(e.target.value)} /></label>
            <CampoPassword etichetta="Password iniziale" autoComplete="new-password" minLength={10} valore={password} onCambia={setPassword}
              aiuto="Almeno 10 caratteri, di cui 5 diversi. Chi la riceve può cambiarla dopo l'accesso." />
            <label>Ruolo
              <select required value={ruolo} onChange={(e) => setRuolo(e.target.value as Ruolo)}>
                <option value="">Scegli</option>
                {(Object.keys(NOMI_RUOLO) as Ruolo[]).map((r) => <option key={r} value={r}>{NOMI_RUOLO[r]}</option>)}
              </select>
            </label>
            {ruolo && <p className="secondario">{COMPITI[ruolo]}</p>}
            {erroreModulo && <p className="errore" role="alert">{erroreModulo}</p>}
            <div className="azioni">
              <button type="submit" className="principale">Crea account</button>
              <button type="button" onClick={() => setNuovo(false)}>Annulla</button>
            </div>
          </form>
        </Dialogo>
      )}
      {daReimpostare && (
        <NuovaPassword account={daReimpostare} onChiudi={() => setDaReimpostare(null)}
          onFatto={() => { setMessaggio({ testo: `Nuova password per ${daReimpostare.username}: va comunicata di persona.` }); setDaReimpostare(null); }} />
      )}
    </>
  );
}

/** Per chi ha dimenticato la password (RF-AUT-05). */
function NuovaPassword({ account, onChiudi, onFatto }: { account: Utente; onChiudi: () => void; onFatto: () => void }) {
  const [password, setPassword] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  async function invia(e: FormEvent) {
    e.preventDefault();
    try {
      await api.post(`/utenti/${account.id}/password`, { password });
      onFatto();
    } catch (x) {
      setErrore((x as Error).message);
    }
  }
  return (
    <Dialogo titolo={`Nuova password per ${account.username}`} onChiudi={onChiudi}>
      <form onSubmit={invia}>
        <p>Le sessioni aperte con questo account si chiudono.</p>
        <CampoPassword etichetta="Password nuova" autoComplete="new-password" autoFocus minLength={10} valore={password} onCambia={setPassword}
          aiuto="Almeno 10 caratteri, di cui 5 diversi." />
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="submit" className="principale">Imposta la password</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </form>
    </Dialogo>
  );
}

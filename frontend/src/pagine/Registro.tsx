// Registro di audit e indicatori di revisione (RF-AUD-03, RF-AUD-04).
import { useState } from "react";
import { Intestazione } from "../componenti/Intestazione";
import { dataOra, percento, senzaIdentificativi } from "../formato";
import type { Indicatori, Voce } from "../tipi";
import { useRisorsa } from "../uso";

const QUANTE = 50;
const leggibile = (azione: string) => azione.replaceAll("_", " ").toLowerCase();

export function Registro() {
  const [utente, setUtente] = useState("");
  const [dal, setDal] = useState("");
  const [al, setAl] = useState("");
  const [azione, setAzione] = useState("");
  const [pagina, setPagina] = useState(0);

  const periodo = new URLSearchParams(Object.entries({ dal, al }).filter(([, v]) => v));
  const filtri = new URLSearchParams([...periodo, ...Object.entries({ utente: utente.trim(), azione }).filter(([, v]) => v)] as [string, string][]);
  filtri.set("pagina", String(pagina));
  filtri.set("quante", String(QUANTE));
  const { dati: registro, errore } = useRisorsa<{ totale: number; azioni: string[]; voci: Voce[] }>(`/audit?${filtri}`);
  const { dati: indicatori } = useRisorsa<Indicatori>(`/indicatori?${periodo}`);
  const cambia = (imposta: (v: string) => void) => (e: { target: { value: string } }) => { imposta(e.target.value); setPagina(0); };
  return (
    <>
      <Intestazione titolo="Registro e indicatori" sotto="Chi ha fatto che cosa e quando. Il registro non si può modificare." />
      <section className="pagina">
        <div className="foglio riquadro filtri">
          <label>Dal<input type="date" value={dal} onChange={cambia(setDal)} /></label>
          <label>Al<input type="date" value={al} onChange={cambia(setAl)} /></label>
          <label>Utente<input value={utente} placeholder="tutti" onChange={cambia(setUtente)} /></label>
          <label>Azione
            <select value={azione} onChange={cambia(setAzione)}>
              <option value="">tutte</option>
              {(registro?.azioni ?? (azione ? [azione] : [])).map((a) => <option key={a} value={a}>{leggibile(a)}</option>)}
            </select>
          </label>
        </div>
        <h2>Come vengono riviste le sintesi</h2>
        {indicatori && (
          <dl className="foglio indicatori">
            <div><dt>Decisioni nel periodo</dt><dd>{indicatori.decisioni}</dd></div>
            <div><dt>Senza aprire tutto il referto</dt><dd>{percento(indicatori.quota_senza_fonte)}</dd></div>
            <div><dt>Durata mediana</dt><dd>{indicatori.durata_mediana_sec === null ? "nessun dato" : `${indicatori.durata_mediana_sec.toLocaleString("it-IT")} s`}</dd></div>
            <div><dt>Correzioni</dt><dd>{percento(indicatori.quota_correzioni)}</dd></div>
          </dl>
        )}
        <h2>Registro</h2>
        {errore && <p className="errore" role="alert">{errore}</p>}
        {registro && (
          <>
            <div className="foglio">
              <table className="elenco impilabile">
                <thead><tr><th>Quando</th><th>Utente</th><th>Azione</th><th>Oggetto</th><th>Dettagli</th></tr></thead>
                <tbody>
                  {registro.voci.map((v) => (
                    <tr key={v.id}><td data-nome="Quando">{dataOra(v.istante)}</td><td data-nome="Utente">{v.utente}</td><td data-nome="Azione">{leggibile(v.azione)}</td><td data-nome="Oggetto" title={v.oggetto}>{senzaIdentificativi(v.oggetto)}</td><td data-nome={v.dettagli ? "Dettagli" : undefined}>{v.dettagli?.replace(/ s$/, "\u00a0s")}</td></tr>
                  ))}
                </tbody>
              </table>
              {!registro.voci.length && <p className="vuoto">Nessuna voce con questi filtri.</p>}
            </div>
            {registro.totale > QUANTE && (
              <p className="paginazione">
                <button type="button" disabled={pagina === 0} onClick={() => setPagina(pagina - 1)}>Più recenti</button>
                {pagina * QUANTE + 1}-{Math.min((pagina + 1) * QUANTE, registro.totale)} di {registro.totale}
                <button type="button" disabled={(pagina + 1) * QUANTE >= registro.totale} onClick={() => setPagina(pagina + 1)}>Meno recenti</button>
              </p>
            )}
          </>
        )}
      </section>
    </>
  );
}

// Pazienti visti dall'amministratore: solo i dati anagrafici, mai referti e sintesi.
import { useState } from "react";
import { EliminaPaziente, PazientiEliminati } from "../componenti/EliminaPaziente";
import { Icona } from "../componenti/Icona";
import { Intestazione } from "../componenti/Intestazione";
import { NuovoPaziente } from "../componenti/NuovoPaziente";
import { corrisponde, data, iniziali } from "../formato";
import type { Paziente } from "../tipi";
import { useRisorsa } from "../uso";

export function Anagrafica() {
  const { dati, errore, ricarica } = useRisorsa<Paziente[]>("/anagrafica");
  const [filtro, setFiltro] = useState("");
  const [nuovo, setNuovo] = useState(false);
  const [daModificare, setDaModificare] = useState<Paziente | null>(null);
  const [daEliminare, setDaEliminare] = useState<Paziente | null>(null);
  const [esito, setEsito] = useState<string | null>(null);
  const [versione, setVersione] = useState(0);   // rilegge anche l'elenco degli eliminati
  const visibili = dati?.filter((p) => corrisponde(p, filtro));
  function fatto(messaggio: string) {
    setEsito(messaggio);
    setVersione((v) => v + 1);
    ricarica();
  }
  return (
    <>
      <Intestazione titolo="Pazienti" sotto="Dati anagrafici. Referti e sintesi li vede solo il medico."
        azioni={<button type="button" className="principale" onClick={() => setNuovo(true)}><Icona nome="nuovo" />Nuovo paziente</button>}>
        <label className="ricerca"><Icona nome="cerca" /><span className="nascosto">Cerca un paziente</span>
          <input type="search" placeholder="Cerca per nome o codice fiscale" value={filtro} onChange={(e) => setFiltro(e.target.value)} />
        </label>
      </Intestazione>
      <section className="pagina">
        {esito && <p className="conferma" role="status">{esito}</p>}
        {errore && <p className="errore" role="alert">{errore}</p>}
        {!dati && !errore && <p className="attesa">Caricamento dei pazienti…</p>}
        {visibili && visibili.length > 0 && (
          <ul className="foglio elenco-pazienti anagrafica">
            {visibili.map((p) => (
              <li key={p.id}>
                <span className="iniziali" aria-hidden="true">{iniziali(p)}</span>
                <span className="chi-e"><strong>{p.cognome} {p.nome}</strong><span className="secondario">Data di nascita {data(p.data_nascita)}</span></span>
                <span className="codice">{p.codice_fiscale}</span>
                <span className="comandi">
                  <button type="button" className="discreto" onClick={() => setDaModificare(p)}><Icona nome="matita" misura={18} />Modifica<span className="nascosto"> {p.cognome} {p.nome}</span></button>
                  <button type="button" className="discreto" onClick={() => setDaEliminare(p)}><Icona nome="cestino" misura={18} />Elimina<span className="nascosto"> {p.cognome} {p.nome}</span></button>
                </span>
              </li>
            ))}
          </ul>
        )}
        {visibili && !visibili.length && <p className="foglio vuoto">{filtro.trim() ? `Nessun paziente corrisponde a «${filtro.trim()}».` : "Nessun paziente in elenco."}</p>}
        <PazientiEliminati key={versione} onRipristinato={(p) => fatto(`${p.cognome} ${p.nome} è di nuovo in elenco.`)} />
      </section>
      {nuovo && <NuovoPaziente onChiudi={() => setNuovo(false)} onCreato={(p) => { setNuovo(false); fatto(`${p.cognome} ${p.nome} è in elenco. Il medico può importare i referti.`); }} />}
      {daModificare && <NuovoPaziente paziente={daModificare} onChiudi={() => setDaModificare(null)} onCreato={(p) => { setDaModificare(null); fatto(`Dati di ${p.cognome} ${p.nome} salvati.`); }} />}
      {daEliminare && <EliminaPaziente paziente={daEliminare} onChiudi={() => setDaEliminare(null)} onEliminato={() => { fatto(`${daEliminare.cognome} ${daEliminare.nome} eliminato dall'elenco.`); setDaEliminare(null); }} />}
    </>
  );
}

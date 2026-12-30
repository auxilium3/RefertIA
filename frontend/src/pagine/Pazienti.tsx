import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { PazientiEliminati } from "../componenti/EliminaPaziente";
import { StatoDellaSintesi } from "../componenti/Etichette";
import { Icona } from "../componenti/Icona";
import { Intestazione } from "../componenti/Intestazione";
import { NuovoPaziente } from "../componenti/NuovoPaziente";
import { corrisponde, eta, iniziali } from "../formato";
import type { PazienteInElenco, StatoSintesi } from "../tipi";
import { useRisorsa } from "../uso";

type Gruppo = "tutti" | "rivedere" | "vuoti" | "pronti";
const NOMI_GRUPPO: Record<Gruppo, string> = { tutti: "Tutti", rivedere: "Da rivedere", vuoti: "Senza referti", pronti: "Verificati" };
const PROSSIMO_PASSO: Record<StatoSintesi, string> = {
  IN_ELABORAZIONE: "Segui l'elaborazione", DA_VERIFICARE: "Inizia la revisione", IN_VERIFICA: "Continua la revisione", VERIFICATA: "Apri la sintesi",
  SCARTATA: "Rielabora i referti", OBSOLETA: "Apri il fascicolo", ERRORE_ELABORAZIONE: "Controlla i referti",
};
const gruppoDi = (p: PazienteInElenco): Gruppo =>
  p.stato_sintesi === null ? "vuoti" : p.stato_sintesi === "VERIFICATA" ? "pronti" : "rivedere";

/** Tra i pazienti da rivedere vengono prima quelli con valori critici. */
const piuUrgente = (a: PazienteInElenco, b: PazienteInElenco) => b.critici - a.critici;

export function Pazienti() {
  const vai = useNavigate();
  const [esito, setEsito] = useState<string | null>((useLocation().state as { esito?: string } | null)?.esito ?? null);
  const { dati, errore, ricarica } = useRisorsa<PazienteInElenco[]>("/pazienti");
  const [filtro, setFiltro] = useState("");
  const [gruppo, setGruppo] = useState<Gruppo>("tutti");
  const [nuovo, setNuovo] = useState(false);
  const quanti = (g: Gruppo) => dati?.filter((p) => g === "tutti" || gruppoDi(p) === g).length ?? 0;
  const visibili = dati?.filter((p) => (gruppo === "tutti" || gruppoDi(p) === gruppo) && corrisponde(p, filtro));
  if (gruppo === "rivedere") visibili?.sort(piuUrgente);
  return (
    <>
      <Intestazione titolo="Pazienti" sotto="Scegli un paziente per leggere la sintesi dei suoi referti."
        azioni={<button type="button" className="principale" onClick={() => setNuovo(true)}><Icona nome="nuovo" />Nuovo paziente</button>}>
        <label className="ricerca"><Icona nome="cerca" /><span className="nascosto">Cerca un paziente</span>
          <input type="search" placeholder="Cerca per nome o codice fiscale" value={filtro} onChange={(e) => setFiltro(e.target.value)} />
        </label>
        <nav className="schede" aria-label="Gruppi di pazienti">
          {(Object.keys(NOMI_GRUPPO) as Gruppo[]).map((g) => (
            <button key={g} type="button" aria-current={g === gruppo ? "page" : undefined} onClick={() => setGruppo(g)}>
              {NOMI_GRUPPO[g]} <span className="quanti">{quanti(g)}</span>
            </button>
          ))}
        </nav>
      </Intestazione>
      <section className="pagina">
        {esito && <p className="conferma" role="status">{esito}</p>}
        {errore && <p className="errore" role="alert">{errore}</p>}
        {!dati && !errore && <p className="attesa">Caricamento dei pazienti…</p>}
        {visibili && visibili.length > 0 && (
          <ul className="foglio elenco-pazienti">
            {visibili.map((p) => (
              <li key={p.id}>
                <span className="iniziali" aria-hidden="true">{iniziali(p)}</span>
                <span className="chi-e">
                  <Link to={`/pazienti/${p.id}`}>{p.cognome} {p.nome}</Link>
                  <span className="secondario">{eta(p.data_nascita)}, {p.codice_fiscale}</span>
                </span>
                <span className="stato">
                  {p.stato_sintesi ? <StatoDellaSintesi stato={p.stato_sintesi} /> : <span className="etichetta neutro">Nessun referto</span>}
                  {p.critici > 0 && <span className="etichetta critico">{p.critici === 1 ? "1 valore critico" : `${p.critici} valori critici`}</span>}
                  {p.referti > 0 && (
                    <span className="secondario">
                      {p.referti === 1 ? "1 referto" : `${p.referti} referti`}
                      {p.da_decidere > 0 && (p.da_decidere === 1 ? ", 1 da rivedere" : `, ${p.da_decidere} da rivedere`)}
                    </span>
                  )}
                </span>
                <span className="passo">{p.stato_sintesi ? PROSSIMO_PASSO[p.stato_sintesi] : "Importa i referti"}<Icona nome="avanti" misura={18} /></span>
              </li>
            ))}
          </ul>
        )}
        {visibili && !visibili.length && (
          <div className="foglio vuoto">
            <p>{filtro.trim() ? `Nessun paziente corrisponde a «${filtro.trim()}».` : "Nessun paziente in questo gruppo."}</p>
            {filtro.trim() && <button type="button" onClick={() => { setFiltro(""); setGruppo("tutti"); }}>Mostra tutti</button>}
          </div>
        )}
        <PazientiEliminati onRipristinato={(p) => { setEsito(`${p.cognome} ${p.nome} è di nuovo in elenco.`); ricarica(); }} />
      </section>
      {nuovo && <NuovoPaziente onChiudi={() => setNuovo(false)} onCreato={(p) => vai(`/pazienti/${p.id}`)} />}
    </>
  );
}

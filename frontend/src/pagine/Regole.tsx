// Regole di gravità: proposta, approvazione e versioni (RF-GRA-06, RF-GRA-07, RF-GRA-08, RF-GRA-09).
import { useState, type FormEvent } from "react";
import { api } from "../api";
import { Dialogo } from "../componenti/Dialogo";
import { Icona } from "../componenti/Icona";
import { Intestazione } from "../componenti/Intestazione";
import { data, leggiNumero, numero } from "../formato";
import type { Impatto, Livello, Regola } from "../tipi";
import { useRisorsa } from "../uso";

export function condizione(r: Regola): string {
  if (r.livello === "CRITICO") {
    return [r.sotto && `minore di ${numero(r.sotto)}`, r.sopra && `maggiore di ${numero(r.sopra)}`].filter(Boolean).join(" o ") + ` ${r.unita ?? ""}`;
  }
  const soglia = r.variazione_relativa ? `${numero(String(Number(r.variazione) * 100))}%` : `${numero(r.variazione)} ${r.unita ?? ""}`;
  return `cambia di oltre ${soglia} entro ${r.entro_giorni} giorni`;
}

export function Regole() {
  const { dati: regole, errore, ricarica } = useRisorsa<Regola[]>("/regole");
  const [modifica, setModifica] = useState<Regola | "nuova" | null>(null);
  const [messaggio, setMessaggio] = useState<{ testo: string; errore?: boolean } | null>(null);

  const [daApprovare, setDaApprovare] = useState<Regola | null>(null);

  async function approvata(r: Regola) {
    setDaApprovare(null);
    setMessaggio({ testo: `Regola ${r.codice} versione ${r.versione} approvata. Vale per le prossime sintesi.` });
    await ricarica();
  }
  if (errore) return <p className="errore" role="alert">{errore}</p>;
  if (!regole) return <p className="attesa">Caricamento delle regole…</p>;
  const inVigore = new Set<string>();   // l'elenco arriva ordinato dalla versione più recente
  return (
    <>
      <Intestazione titolo="Regole di gravità" sotto="Decidono quando un valore è critico. Soglie dimostrative: una regola approvata non si modifica, si propone una nuova versione."
        azioni={<button type="button" className="principale" onClick={() => setModifica("nuova")}><Icona nome="nuovo" />Proponi una regola</button>} />
      <section className="pagina">
        {messaggio && <p className={messaggio.errore ? "errore" : "conferma"} role="status">{messaggio.testo}</p>}
        {modifica && (
          <ModuloRegola key={modifica === "nuova" ? "nuova" : modifica.id} iniziale={modifica === "nuova" ? undefined : modifica} onAnnulla={() => setModifica(null)}
            onProposta={async (r) => {
              setModifica(null);
              setMessaggio({ testo: `Regola ${r.codice} versione ${r.versione} proposta. Non si applica finché non viene approvata.` });
              await ricarica();
            }} />
        )}
        <div className="foglio">
          <table className="elenco impilabile">
            <thead><tr><th>Regola</th><th>Parametro</th><th>Livello</th><th>Condizione</th><th>Fonte</th><th>Stato</th><th><span className="nascosto">Azioni</span></th></tr></thead>
            <tbody>
              {regole.map((r) => {
                const attiva = r.stato === "APPROVATA" && !inVigore.has(r.codice);
                if (attiva) inVigore.add(r.codice);
                return (
                  <tr key={r.id} className={r.stato === "APPROVATA" && !attiva ? "superata" : undefined}>
                    <td className="codice-regola"><strong>{r.codice}</strong> v{r.versione}</td>
                    <td data-nome="Parametro">{r.parametro}</td>
                    <td data-nome="Livello">{r.livello === "CRITICO" ? "critico" : "variazione rilevante"}</td>
                    <td data-nome="Condizione">{condizione(r)}</td>
                    <td data-nome="Fonte">{r.fonte}</td>
                    <td data-nome="Stato">
                      <span className={`etichetta ${r.stato === "PROPOSTA" ? "attenzione" : attiva ? "bene" : "neutro"}`}>
                        {r.stato === "PROPOSTA" ? "proposta" : attiva ? "in vigore" : "versione precedente"}
                      </span>
                      <small className="secondario">
                        {r.stato === "PROPOSTA" ? `da ${r.proposta_da}` : `approvata da ${r.approvata_da ?? "file di configurazione"} il ${data(r.approvata_il)}`}
                      </small>
                    </td>
                    <td>
                      {r.stato === "PROPOSTA" && <button type="button" className="principale" onClick={() => setDaApprovare(r)}>Approva</button>}
                      {attiva && <button type="button" className="testuale" onClick={() => setModifica(r)}>Nuova versione<span className="nascosto"> di {r.codice}</span></button>}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
      {daApprovare && (
        <Approvazione proposta={daApprovare} inVigore={regole.find((r) => r.codice === daApprovare.codice && r.stato === "APPROVATA")}
          onChiudi={() => setDaApprovare(null)} onApprovata={() => approvata(daApprovare)} />
      )}
    </>
  );
}

/** Prima di approvare si vede che cosa cambierebbe sui valori già in archivio (RF-GRA-09). */
function Approvazione({ proposta: p, inVigore, onChiudi, onApprovata }: { proposta: Regola; inVigore?: Regola; onChiudi: () => void; onApprovata: () => void }) {
  const { dati: impatto, errore: erroreImpatto } = useRisorsa<Impatto>(`/regole/${p.id}/impatto`);
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const segnalati = p.livello === "CRITICO" ? "critici" : "con una variazione rilevante";
  async function approva() {
    setInCorso(true);
    try {
      await api.post(`/regole/${p.id}/approva`);
      onApprovata();
    } catch (e) {
      setErrore((e as Error).message);
      setInCorso(false);
    }
  }
  return (
    <Dialogo titolo={`Approvare ${p.codice} versione ${p.versione}?`} onChiudi={onChiudi}>
      <div className="approvazione">
        <dl>
          {inVigore && <div><dt>Oggi, versione {inVigore.versione}</dt><dd>{condizione(inVigore)}</dd></div>}
          <div><dt>Proposta di {p.proposta_da}</dt><dd>{condizione(p)}</dd></div>
        </dl>
        {impatto && (
          <div className="impatto">
            <h3>Effetto sui valori di {p.parametro.toLowerCase()} in archivio</h3>
            {impatto.valori === 0 ? <p>Non ci sono ancora valori con cui fare la prova.</p> : (
              <>
                <p>Su {impatto.valori === 1 ? "1 valore" : `${impatto.valori} valori`} ne risulterebbero {segnalati} <strong>{impatto.con_la_proposta}</strong>; oggi sono <strong>{impatto.oggi}</strong>.</p>
                {impatto.in_piu > 0 && <p>{impatto.in_piu === 1 ? "1 valore in più verrebbe segnalato." : `${impatto.in_piu} valori in più verrebbero segnalati.`}</p>}
                {impatto.in_meno > 0 && <p className="avviso"><Icona nome="attenzione" misura={18} />{impatto.in_meno === 1 ? "1 valore oggi segnalato non lo sarebbe più." : `${impatto.in_meno} valori oggi segnalati non lo sarebbero più.`}</p>}
              </>
            )}
          </div>
        )}
        {erroreImpatto && <p className="errore" role="alert">{erroreImpatto}</p>}
        <p className="secondario">Una regola approvata non si modifica più: per cambiarla si propone una nuova versione. Le sintesi già composte non cambiano.</p>
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="button" className="principale" disabled={inCorso || (!impatto && !erroreImpatto)} onClick={approva}>Approva la regola</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </div>
    </Dialogo>
  );
}

function ModuloRegola({ iniziale, onProposta, onAnnulla }: { iniziale?: Regola; onProposta: (r: Regola) => void; onAnnulla: () => void }) {
  const { dati: parametri } = useRisorsa<{ loinc: string; nome: string; unita: string[] }[]>("/regole/parametri");
  const [codice, setCodice] = useState(iniziale?.codice ?? "");
  const [loinc, setLoinc] = useState(iniziale?.loinc ?? "");
  const [unita, setUnita] = useState(iniziale?.unita ?? "");
  const [livello, setLivello] = useState<Livello>(iniziale?.livello ?? "CRITICO");
  const [sotto, setSotto] = useState(numero(iniziale?.sotto ?? null));
  const [sopra, setSopra] = useState(numero(iniziale?.sopra ?? null));
  const [relativa, setRelativa] = useState(iniziale?.variazione_relativa ?? true);
  const [soglia, setSoglia] = useState(iniziale?.variazione ? numero(String(Number(iniziale.variazione) * (iniziale.variazione_relativa ? 100 : 1))) : "");
  const [giorni, setGiorni] = useState(String(iniziale?.entro_giorni ?? 7));
  const [fonte, setFonte] = useState(iniziale?.fonte ?? "");
  const [errore, setErrore] = useState<string | null>(null);
  const parametro = parametri?.find((p) => p.loinc === loinc);

  async function invia(e: FormEvent) {
    e.preventDefault();
    const [a, b, c] = [sotto, sopra, soglia].map((x) => (x.trim() ? leggiNumero(x) : undefined));
    if (a === null || b === null || c === null) return setErrore("Le soglie devono essere numeri, per esempio 6,2.");
    const condizioneRegola = livello === "CRITICO"
      ? { sotto: a ?? null, sopra: b ?? null }
      : { variazione: c && relativa ? String(Number((Number(c) / 100).toFixed(4))) : c ?? null, variazione_relativa: relativa, entro_giorni: Number(giorni) };
    try {
      onProposta(await api.post<Regola>("/regole", { codice: codice.trim().toUpperCase(), loinc, unita, livello, fonte, ...condizioneRegola }));
    } catch (x) {
      setErrore((x as Error).message);
    }
  }
  return (
    <form className="foglio modulo riquadro" onSubmit={invia}>
      <h2 className="larga">{iniziale ? `Nuova versione di ${iniziale.codice}` : "Proponi una regola"}</h2>
      <label>Codice<input required disabled={!!iniziale} placeholder="LAB-K-03" value={codice} onChange={(e) => setCodice(e.target.value)} /></label>
      <label>Parametro
        <select required disabled={!!iniziale} value={loinc} onChange={(e) => {
          setLoinc(e.target.value);
          setUnita(parametri?.find((p) => p.loinc === e.target.value)?.unita[0] ?? "");
        }}>
          <option value="">Scegli</option>
          {parametri?.map((p) => <option key={p.loinc} value={p.loinc}>{p.nome}</option>)}
        </select>
      </label>
      <label>Unità
        <select required value={unita} onChange={(e) => setUnita(e.target.value)}>
          {(parametro?.unita ?? [unita]).map((u) => <option key={u}>{u}</option>)}
        </select>
      </label>
      <label>Livello
        <select disabled={!!iniziale} value={livello} onChange={(e) => setLivello(e.target.value as Livello)}>
          <option value="CRITICO">critico</option><option value="VARIAZIONE_RILEVANTE">variazione rilevante</option>
        </select>
      </label>
      {livello === "CRITICO" ? (
        <>
          <label>Critico se minore di<input inputMode="decimal" value={sotto} onChange={(e) => setSotto(e.target.value)} /></label>
          <label>Critico se maggiore di<input inputMode="decimal" value={sopra} onChange={(e) => setSopra(e.target.value)} /></label>
        </>
      ) : (
        <>
          <label>Tipo di variazione
            <select value={relativa ? "r" : "a"} onChange={(e) => setRelativa(e.target.value === "r")}>
              <option value="r">percentuale</option><option value="a">nell'unità del valore</option>
            </select>
          </label>
          <label>Oltre {relativa ? "(%)" : `(${unita})`}<input required inputMode="decimal" value={soglia} onChange={(e) => setSoglia(e.target.value)} /></label>
          <label>Entro giorni<input required type="number" min={1} value={giorni} onChange={(e) => setGiorni(e.target.value)} /></label>
        </>
      )}
      <label className="larga">Fonte<input required minLength={3} value={fonte} onChange={(e) => setFonte(e.target.value)} /></label>
      {errore && <p className="errore larga" role="alert">{errore}</p>}
      <div className="azioni larga">
        <button type="submit" className="principale">Proponi</button>
        <button type="button" onClick={onAnnulla}>Annulla</button>
      </div>
    </form>
  );
}

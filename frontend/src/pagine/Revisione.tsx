// Revisione: una domanda per volta, con la frase del referto accanto; alla fine un riepilogo (RF-REV).
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ErroreApi } from "../api";
import { Dialogo } from "../componenti/Dialogo";
import { Estratto, nomeReferto } from "../componenti/Estratto";
import { Attributi, DettaglioDato } from "../componenti/Etichette";
import { Fonte, origineDellElemento } from "../componenti/Fonte";
import { Icona, type NomeIcona } from "../componenti/Icona";
import { MiniIntervallo } from "../componenti/MiniIntervallo";
import { ModuloReperto, ModuloValore } from "../componenti/ModuliDato";
import { TogliReferto } from "../componenti/TogliReferto";
import { descrivi, dettagli, diversi, domanda, dubbioSulReferto, lettura, perche, risposte, secondoIlControllo } from "../domande";
import { avvisoSintesi, dataOra, nomeDato, NOMI_CLASSE, titoloElemento } from "../formato";
import type { Coda, Decisione, Elemento, RefertoAperto, Reperto, VistaPaziente } from "../tipi";
import { useRisorsa, useTitolo } from "../uso";

const NOMI_DECISIONE: Record<Decisione, string> = { CONFERMO: "confermato", CORREGGO: "corretto", NON_PERTINENTE: "non serve" };
const ICONE: Record<Decisione, NomeIcona> = { CONFERMO: "spunta", CORREGGO: "matita", NON_PERTINENTE: "togli" };
const indirizzo = (elementi: Elemento[], id: string | null) => (id ? String(elementi.findIndex((e) => e.id === id) + 1) : "riepilogo");
const primoDaDecidere = (elementi: Elemento[]) => elementi.find((e) => !e.decisione)?.id ?? null;

export function Revisione() {
  const { id = "" } = useParams();
  const vai = useNavigate();
  const [coda, setCoda] = useState<Coda | null>(null);
  const [errore, setErrore] = useState<string | null>(null);
  // La domanda sta nell'indirizzo: ricaricando la pagina si resta lì, e «Indietro» del browser torna alla precedente.
  const [parametri, setParametri] = useSearchParams();
  const quale = parametri.get("domanda");
  useTitolo(coda ? `Revisione di ${coda.paziente.cognome} ${coda.paziente.nome}` : "Revisione");

  useEffect(() => {
    let attiva = true;
    (async () => {
      try {
        const paziente = await api.get<VistaPaziente>(`/pazienti/${id}`);
        if (!paziente.sintesi || !["DA_VERIFICARE", "IN_VERIFICA"].includes(paziente.sintesi.stato)) {
          if (attiva) vai(`/pazienti/${id}`, { replace: true });   // niente da rivedere: già confermata, scartata o in lettura
          return;
        }
        const c = await api.post<Coda>(`/sintesi/${paziente.sintesi.id}/coda/apertura`);
        if (!attiva) return;
        setCoda(c);
        if (!quale) setParametri({ domanda: indirizzo(c.elementi, primoDaDecidere(c.elementi)) }, { replace: true });
      } catch (e) {
        if (attiva) setErrore((e as Error).message);
      }
    })();
    return () => { attiva = false; };
  }, [id]);

  if (errore) {
    return <section className="pagina"><p className="errore" role="alert">{errore}</p><p><Link to={`/pazienti/${id}`}>Torna al paziente</Link></p></section>;
  }
  if (!coda) return <p className="attesa">Preparo le domande…</p>;

  const elementi = coda.elementi;
  const posizione = Number(quale) - 1;   // fuori dall'elenco: si vede il riepilogo
  const attuale = elementi[posizione];
  const setScelto = (elemento: string | null) => setParametri({ domanda: indirizzo(elementi, elemento) });
  const decisi = elementi.filter((e) => e.decisione).length;
  const rileggi = async () => setCoda(await api.get<Coda>(`/sintesi/${coda.id}/coda`));

  async function dopoDecisione(nuovo: Elemento) {
    // Corretto un dato, la domanda sulla stessa frase può non servire più: la coda si rilegge.
    const aggiornata = await api.get<Coda>(`/sintesi/${coda!.id}/coda`)
      .catch(() => ({ ...coda!, elementi: elementi.map((e) => (e.id === nuovo.id ? nuovo : e)) }));
    const qui = aggiornata.elementi.findIndex((e) => e.id === nuovo.id);
    // Si va avanti da qui; finiti gli elementi seguenti si torna a quelli saltati, poi al riepilogo.
    const prossimo = primoDaDecidere([...aggiornata.elementi.slice(qui + 1), ...aggiornata.elementi.slice(0, qui)]);
    setCoda(aggiornata);
    setParametri({ domanda: indirizzo(aggiornata.elementi, prossimo) });
  }
  return (
    <>
      <header className="guida">
        <div className="guida-interno">
          <Link to={`/pazienti/${id}`} className="indietro"><Icona nome="indietro" misura={16} />Fascicolo</Link>
          <h1>Revisione di {coda.paziente.cognome} {coda.paziente.nome}</h1>
          <button type="button" className={attuale ? undefined : "nascosto"} disabled={!attuale} onClick={() => setScelto(null)}>Riepilogo</button>
          <div className="avanzata">
            <progress aria-label="Avanzamento della revisione" max={elementi.length || 1} value={elementi.length ? decisi : 1} />
            <p>{decisi} decisi su {elementi.length}</p>
          </div>
        </div>
      </header>
      {attuale ? (
        <Domanda key={attuale.id} pazienteId={id} elemento={attuale} numero={posizione + 1} totale={elementi.length} onDeciso={dopoDecisione}
          onAlterato={() => { rileggi().catch(() => {}); }}
          onIndietro={posizione > 0 ? () => setScelto(elementi[posizione - 1]!.id) : undefined}
          onAvanti={() => setScelto(elementi[posizione + 1]?.id ?? null)} />
      ) : <Riepilogo coda={coda} decisi={decisi} onApri={setScelto} onRileggi={rileggi} />}
    </>
  );
}

// ------------------------------------------------------------------ una domanda
function Domanda({ pazienteId, elemento: e, numero, totale, onDeciso, onAlterato, onIndietro, onAvanti }: {
  pazienteId: string; elemento: Elemento; numero: number; totale: number; onDeciso: (e: Elemento) => Promise<void>; onAlterato: () => void;
  onIndietro?: () => void; onAvanti: () => void;
}) {
  const vai = useNavigate();
  const apertaAlle = useRef(Date.now());   // durata: dall'apertura dell'elemento alla decisione (RF-AUD-01)
  const [fonteAperta, setFonteAperta] = useState(false);   // resta vero anche dopo avere chiuso il referto
  const [mostraReferto, setMostraReferto] = useState(false);
  const [correzione, setCorrezione] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [superata, setSuperata] = useState(false);
  const [daTogliere, setDaTogliere] = useState(false);
  const [inCorso, setInCorso] = useState(true);
  const { dati: referto, errore: erroreReferto } = useRisorsa<RefertoAperto>(`/referti/${e.referto.id}`);
  const titolo = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    titolo.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
    // Le risposte si attivano dopo un attimo: un doppio clic non deve decidere anche la domanda seguente.
    const attesa = setTimeout(() => setInCorso(false), 400);
    return () => clearTimeout(attesa);
  }, []);
  useEffect(() => { if (referto?.alterato) onAlterato(); }, [referto?.alterato]);

  async function decidi(decisione: Decisione, dati: object = {}) {
    setInCorso(true);
    setErrore(null);
    try {
      const nuovo = await api.patch<Elemento>(`/elementi/${e.id}`, {
        decisione, fonte_aperta: fonteAperta, durata_sec: Math.min(86400, Math.round((Date.now() - apertaAlle.current) / 1000)), ...dati,
      });
      await onDeciso({ ...nuovo, precedente: e.precedente });
    } catch (x) {
      const superata = x instanceof ErroreApi && (x.corpo.stato === "OBSOLETA" || x.corpo.stato === "SCARTATA" || x.corpo.stato === "VERIFICATA");
      setSuperata(superata);
      setErrore(superata ? "La sintesi è cambiata mentre la rivedevi, per esempio perché è arrivato un nuovo referto. Questa decisione non è stata salvata." : (x as Error).message);
      setInCorso(false);
    }
  }
  const d = e.dato;
  const reperto = d?.tipo === "REPERTO" ? d : undefined;
  const differenze = reperto ? diversi(reperto) : [];
  const modulo = { inCorso, onAnnulla: () => setCorrezione(false) };
  return (
    <div className="domanda">
      <p className="contatore">Domanda {numero} di {totale}</p>
      <ul className="perche">{perche(e).map((m) => <li key={m}>{m}</li>)}</ul>
      <div className="confronto">
        <section aria-label="Dal referto">
          <h2>Il referto dice</h2>
          {erroreReferto && <p className="errore" role="alert">{erroreReferto}</p>}
          {referto ? <Estratto elemento={e} referto={referto} /> : !erroreReferto && <p className="secondario">Apro il referto…</p>}
          <p className="provenienza">{nomeReferto(e.referto)}
            <button type="button" className="testuale" onClick={() => { setFonteAperta(true); setMostraReferto(true); }}>Vedi tutto il referto</button>
          </p>
        </section>
        <section aria-label="Letto da RefertIA">
          <h2>RefertIA ha capito</h2>
          <p className="lettura">{lettura(e)}</p>
          {d?.tipo === "VALORE" && <MiniIntervallo valore={d} />}
          {reperto && !differenze.length && <Attributi dato={reperto} />}
          {reperto && differenze.length > 0 && (
            <dl className="letture">
              <div><dt>L'IA</dt><dd>{descrivi(reperto, differenze)}</dd></div>
              <div><dt>Il controllo automatico</dt><dd>{descrivi(reperto.analizzatore!, differenze)}</dd></div>
            </dl>
          )}
          {dettagli(e).map((x) => <p key={x} className="secondario">{x}</p>)}
        </section>
      </div>

      {correzione ? (
        <section className="foglio riquadro">
          <h2>{d ? "Scrivi il dato giusto" : "Scrivi che cosa manca"}</h2>
          {d?.tipo === "VALORE" || (!d && !e.frase)
            ? <ModuloValore iniziale={d?.tipo === "VALORE" ? d : undefined} chiediRiga={!d} etichettaInvio="Salva e continua" {...modulo} onInvia={(valore) => decidi("CORREGGO", { valore })} />
            : <ModuloReperto iniziale={reperto} suggerimento={e.frase?.testo.replace(/\.$/, "")} etichettaInvio="Salva e continua" {...modulo} onInvia={(r) => decidi("CORREGGO", { reperto: r })} />}
        </section>
      ) : (
        <>
          <h2 className="quesito" ref={titolo} tabIndex={-1}>{domanda(e)}</h2>
          {reperto && differenze.length > 0
            ? <Letture reperto={reperto} inCorso={inCorso} onIA={() => decidi("CONFERMO")} onControllo={() => decidi("CORREGGO", { reperto: secondoIlControllo(reperto) })}
                onAMano={() => setCorrezione(true)} onNonServe={() => decidi("NON_PERTINENTE")} />
            : (
              <div className="risposte" role="group" aria-label="Decisione">
                {risposte(e).map((r) => (
                  <button key={r.decisione} type="button" className={r.decisione.toLowerCase()} disabled={inCorso} aria-pressed={e.decisione === r.decisione}
                    onClick={() => (r.decisione === "CORREGGO" ? setCorrezione(true) : decidi(r.decisione))}>
                    <Icona nome={ICONE[r.decisione]} misura={24} /><span>{r.nome}<small>{r.spiegazione}</small></span>
                  </button>
                ))}
                {dubbioSulReferto(e) && (
                  <button type="button" className="togli" disabled={inCorso} onClick={() => setDaTogliere(true)}>
                    <Icona nome="cestino" misura={24} /><span>No, lo tolgo<small>La sintesi si ricompone senza</small></span>
                  </button>
                )}
              </div>
            )}
          {e.precedente && !e.decisione && (
            <p className="precedente"><Icona nome="ripeti" misura={17} />L'ultima volta, il {dataOra(e.precedente.deciso_il).slice(0, 10)}, {e.precedente.deciso_da} aveva risposto: <strong>{NOMI_DECISIONE[e.precedente.decisione]}</strong>.</p>
          )}
        </>
      )}
      {errore && <p className="errore" role="alert">{errore}</p>}
      {superata && <p><Link to={`/pazienti/${pazienteId}`}>Torna al fascicolo per continuare</Link></p>}
      {e.decisione && !correzione && (
        <p className="gia-deciso"><Icona nome="spunta" misura={18} />Hai già deciso: {NOMI_DECISIONE[e.decisione]}{e.dato_medico ? `, ${nomeDato(e.dato_medico)}` : ""}. Puoi cambiare fino alla conferma.</p>
      )}
      <nav className="passi" aria-label="Altre domande">
        <button type="button" disabled={!onIndietro} onClick={onIndietro}><Icona nome="indietro" misura={18} />Precedente</button>
        <button type="button" onClick={onAvanti}>{e.decisione ? "Avanti" : "Salta per ora"}<Icona nome="avanti" misura={18} /></button>
      </nav>
      {d && <details className="controlli-dato"><summary>Dettagli dei controlli</summary><DettaglioDato dato={d} /></details>}
      {mostraReferto && (
        <Dialogo titolo="Referto completo" laterale onChiudi={() => setMostraReferto(false)}>
          <Fonte origine={origineDellElemento(e)} onAlterato={onAlterato} />
        </Dialogo>
      )}
      {daTogliere && (
        <TogliReferto pazienteId={pazienteId} referto={e.referto} onChiudi={() => setDaTogliere(false)} onTolto={() => vai(`/pazienti/${pazienteId}?scheda=referti`)} />
      )}
    </div>
  );
}

/** Le due letture diventano due risposte: basta scegliere quella giusta. L'ordine è sempre lo stesso. */
function Letture({ reperto: r, inCorso, onIA, onControllo, onAMano, onNonServe }: {
  reperto: Reperto; inCorso: boolean; onIA: () => void; onControllo: () => void; onAMano: () => void; onNonServe: () => void;
}) {
  const quali = diversi(r);
  return (
    <>
      <div className="risposte due" role="group" aria-label="Decisione">
        <button type="button" disabled={inCorso} onClick={onIA}><span>{descrivi(r, quali)}<small>Come ha letto l'IA</small></span></button>
        <button type="button" disabled={inCorso} onClick={onControllo}>
          <span>{descrivi(r.analizzatore!, quali)}<small>Come ha letto il controllo automatico{r.analizzatore!.espressione ? `, per l'espressione «${r.analizzatore!.espressione}»` : ""}</small></span>
        </button>
      </div>
      <p className="altrimenti">Nessuna delle due?
        <button type="button" className="testuale" disabled={inCorso} onClick={onAMano}>Correggo a mano</button>
        <button type="button" className="testuale" disabled={inCorso} onClick={onNonServe}>Non serve alla sintesi</button>
      </p>
    </>
  );
}

// ------------------------------------------------------------------ riepilogo
function Riepilogo({ coda, decisi, onApri, onRileggi }: { coda: Coda; decisi: number; onApri: (id: string) => void; onRileggi: () => Promise<void> }) {
  const vai = useNavigate();
  const [scarto, setScarto] = useState(false);
  const [errore, setErrore] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const elementi = coda.elementi;
  const mancano = elementi.length - decisi;
  const fascicolo = `/pazienti/${coda.paziente.id}`;

  async function conferma() {
    setInCorso(true);
    try {
      await api.post(`/sintesi/${coda.id}/conferma`);
      vai(`${fascicolo}?scheda=sintesi`);
    } catch (e) {
      setErrore((e as Error).message);
      if (e instanceof ErroreApi) await onRileggi().catch(() => {});
      setInCorso(false);
    }
  }
  return (
    <div className="domanda riepilogo">
      <div className={`esito${mancano ? "" : " pronto"}`}>
        <h2>{mancano === 1 ? "Manca 1 decisione" : mancano ? `Mancano ${mancano} decisioni` : elementi.length ? "Hai finito" : "Niente da rivedere"}</h2>
        <p>{mancano ? "Quando avrai risposto a tutto potrai confermare la sintesi." : "Controlla le tue risposte, poi conferma: la sintesi risulterà verificata a tuo nome."}</p>
        <div className="azioni">
          {mancano > 0 && <button type="button" className="principale" onClick={() => onApri(primoDaDecidere(elementi)!)}>Continua<Icona nome="avanti" /></button>}
          <button type="button" className={mancano ? undefined : "principale"} disabled={inCorso || mancano > 0} onClick={conferma}><Icona nome="spunta" />Conferma la sintesi</button>
        </div>
        <p className="secondario">{avvisoSintesi(coda.stato)}</p>
      </div>
      {errore && <p className="errore" role="alert">{errore}</p>}
      {[...new Set(elementi.map((e) => e.priorita))].map((c) => (
        <section key={c} className="foglio gruppo">
          <h3>{NOMI_CLASSE[c]}</h3>
          <ul>
            {elementi.filter((e) => e.priorita === c).map((e) => (
              <li key={e.id}>
                <span className="voce">{titoloElemento(e)}<span className="secondario">{nomeReferto(e.referto)}</span></span>
                {e.decisione ? <span className={`deciso ${e.decisione.toLowerCase()}`}><Icona nome={ICONE[e.decisione]} misura={16} />{NOMI_DECISIONE[e.decisione]}</span> : <span className="etichetta attenzione">da decidere</span>}
                <button type="button" className="testuale" onClick={() => onApri(e.id)}>{e.decisione ? "Cambia" : "Rispondi"}<span className="nascosto">: {titoloElemento(e)}</span></button>
              </li>
            ))}
          </ul>
        </section>
      ))}
      <p className="altrimenti">La sintesi è inutilizzabile? <button type="button" className="testuale" onClick={() => setScarto(true)}>Scarta la sintesi</button></p>
      {scarto && <Scarto sintesiId={coda.id} onChiudi={() => setScarto(false)} onScartata={() => vai(fascicolo)} />}
    </div>
  );
}

function Scarto({ sintesiId, onChiudi, onScartata }: { sintesiId: string; onChiudi: () => void; onScartata: () => void }) {
  const [motivo, setMotivo] = useState("");
  const [errore, setErrore] = useState<string | null>(null);
  async function invia(e: FormEvent) {
    e.preventDefault();
    try {
      await api.post(`/sintesi/${sintesiId}/scarta`, { motivo });
      onScartata();
    } catch (x) {
      setErrore((x as Error).message);
    }
  }
  return (
    <Dialogo titolo="Scarta la sintesi" onChiudi={onChiudi}>
      <form onSubmit={invia}>
        <p>La sintesi non si potrà più confermare. Referti e decisioni restano registrati.</p>
        <label>Motivo<textarea required minLength={3} rows={3} value={motivo} onChange={(e) => setMotivo(e.target.value)} /></label>
        {errore && <p className="errore" role="alert">{errore}</p>}
        <div className="azioni">
          <button type="submit" className="principale">Scarta la sintesi</button>
          <button type="button" onClick={onChiudi}>Annulla</button>
        </div>
      </form>
    </Dialogo>
  );
}

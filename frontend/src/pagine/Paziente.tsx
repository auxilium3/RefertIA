import { useCallback, useRef, useState, type DragEvent, type ReactNode } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, ErroreApi } from "../api";
import { Andamenti } from "../componenti/Andamenti";
import { ControlliConsigliati } from "../componenti/ControlliConsigliati";
import { Dialogo } from "../componenti/Dialogo";
import { EliminaPaziente } from "../componenti/EliminaPaziente";
import { Attributi, DettaglioDato, StatoDellaSintesi, StatoDelReferto } from "../componenti/Etichette";
import { Fonte, origineDelDato, type Origine } from "../componenti/Fonte";
import { Icona } from "../componenti/Icona";
import { Intestazione } from "../componenti/Intestazione";
import { MiniIntervallo } from "../componenti/MiniIntervallo";
import { NuovoPaziente } from "../componenti/NuovoPaziente";
import { Percorso } from "../componenti/Percorso";
import { ScriviData } from "../componenti/ScriviData";
import { TestoRiga } from "../componenti/TestoRiga";
import { TogliReferto } from "../componenti/TogliReferto";
import { avvisoSintesi, data, dataOra, eta, INDICE_SEZIONI, NOMI_SEZIONE } from "../formato";
import type { Dato, Referto, Riga, Sezione, Sintesi, VistaPaziente } from "../tipi";
import { useRisorsa } from "../uso";

const SCHEDE = ["sintesi", "referti", "andamenti", "follow-up"] as const;
type Scheda = (typeof SCHEDE)[number];
const NOMI_SCHEDA: Record<Scheda, string> = { sintesi: "Sintesi", referti: "Referti", andamenti: "Andamenti", "follow-up": "Follow-up" };
type Aperto = { origine: Origine; dato?: Dato };

export function Paziente() {
  const { id = "" } = useParams();
  const vai = useNavigate();
  const [parametri, setParametri] = useSearchParams();
  const { dati: paziente, errore, ricarica } = useRisorsa<VistaPaziente>(`/pazienti/${id}`);
  const [aperto, setAperto] = useState<Aperto | null>(null);
  const [versione, setVersione] = useState(0);   // cambia quando i dati del paziente vanno riletti
  const [messaggio, setMessaggio] = useState<{ testo: string; errore?: boolean } | null>(null);
  const [inCorso, setInCorso] = useState(false);
  const [modifica, setModifica] = useState(false);
  const [elimina, setElimina] = useState(false);
  const [daCopiare, setDaCopiare] = useState<string | null>(null);   // il browser non permette la copia automatica

  const aggiorna = useCallback(async () => {
    await ricarica();
    setVersione((v) => v + 1);
  }, [ricarica]);

  if (errore) return <section className="pagina"><p className="errore" role="alert">{errore}</p></section>;
  if (!paziente) return <p className="attesa">Caricamento del fascicolo…</p>;
  const { sintesi } = paziente;
  const referti = paziente.referti.filter((r) => !r.escluso_il);
  const richiesta = parametri.get("scheda") as Scheda;
  // Un fascicolo vuoto si apre dove si importano i referti.
  const scheda = SCHEDE.includes(richiesta) ? richiesta : sintesi ? "sintesi" : "referti";
  const apriScheda = (s: Scheda) => { setAperto(null); setParametri({ scheda: s }, { replace: true }); };

  async function esegui(azione: () => Promise<string | null>) {
    setInCorso(true);
    try {
      const testo = await azione();
      setMessaggio(testo ? { testo } : null);
    } catch (e) {
      setMessaggio({ testo: (e as Error).message, errore: true });
    } finally {
      setInCorso(false);
    }
  }
  const copia = () => esegui(async () => {
    const { testo } = await api.get<{ testo: string }>(`/sintesi/${sintesi!.id}/testo`);
    try {
      await navigator.clipboard.writeText(testo);
    } catch {
      setDaCopiare(testo);
      return null;
    }
    return "Sintesi copiata: si può incollare nel diario clinico.";
  });
  const rielabora = () => esegui(async () => {
    await api.post(`/pazienti/${id}/elaborazione`);
    await aggiorna();
    return null;
  });

  const daRivedere = sintesi ? sintesi.coda.totale - sintesi.coda.decisi : 0;
  const inLettura = sintesi?.stato === "IN_ELABORAZIONE";
  const inErrore = referti.some((r) => r.stato === "ERRORE");
  const azioni = (
    <>
      {!referti.length && scheda !== "referti" && (
        <button type="button" className="principale" onClick={() => apriScheda("referti")}><Icona nome="carica" />Importa i referti</button>
      )}
      {(sintesi?.stato === "SCARTATA" || (inErrore && sintesi?.stato !== "IN_ELABORAZIONE")) && (
        <button type="button" disabled={inCorso} onClick={rielabora}><Icona nome="ripeti" />Rielabora i referti</button>
      )}
      {(sintesi?.stato === "DA_VERIFICARE" || sintesi?.stato === "IN_VERIFICA") && (
        <button type="button" className="principale" onClick={() => vai(`/pazienti/${id}/revisione`)}>
          {sintesi.stato === "DA_VERIFICARE" ? "Inizia la revisione" : daRivedere ? "Continua la revisione" : "Vai alla conferma"}<Icona nome="avanti" />
        </button>
      )}
      {sintesi?.stato === "VERIFICATA" && (
        <button type="button" className="principale" disabled={inCorso} onClick={copia}><Icona nome="copia" />Copia nel diario clinico</button>
      )}
    </>
  );
  return (
    <>
      <Intestazione larga={!!aperto} indietro={{ a: "/pazienti", testo: "Pazienti" }} titolo={`${paziente.cognome} ${paziente.nome}`}
        sotto={`${eta(paziente.data_nascita)}, data di nascita ${data(paziente.data_nascita)}, codice fiscale ${paziente.codice_fiscale}`}
        azioni={(
          <>
            {sintesi && <StatoDellaSintesi stato={sintesi.stato} />}
            <button type="button" disabled={inLettura} onClick={() => setModifica(true)}><Icona nome="matita" misura={18} />Modifica dati</button>
            <button type="button" disabled={inLettura} onClick={() => setElimina(true)}><Icona nome="cestino" misura={18} />Elimina</button>
          </>
        )}>
        <Percorso paziente={paziente} azione={azioni} onFine={aggiorna} />
        <nav className="schede" aria-label="Contenuto del fascicolo">
          {SCHEDE.map((s) => (
            <button key={s} type="button" aria-current={s === scheda ? "page" : undefined} onClick={() => apriScheda(s)}>
              {NOMI_SCHEDA[s]}{s === "referti" && <> <span className="quanti">{referti.length}</span></>}
            </button>
          ))}
        </nav>
      </Intestazione>
      <section className={`pagina paziente${aperto ? " con-fonte" : ""}`}>
        <div className="colonna">
          {messaggio && <p className={messaggio.errore ? "errore" : "conferma"} role="status">{messaggio.testo}</p>}
          {scheda === "sintesi" && <SchedaSintesi key={versione} paziente={paziente} onApri={setAperto} aperto={aperto} onImporta={() => apriScheda("referti")} />}
          {scheda === "referti" && <SchedaReferti paziente={paziente} aperto={aperto} onApri={setAperto} onChiudi={() => apriScheda("referti")} onInizio={() => apriScheda("referti")} onCambio={aggiorna} />}
          {scheda === "andamenti" && <Andamenti key={versione} id={id} onApri={setAperto} />}
          {scheda === "follow-up" && <ControlliConsigliati key={versione} id={id} onApri={setAperto} />}
        </div>
        {aperto && (
          <aside className="colonna-fonte">
            <button type="button" className="chiudi" onClick={() => setAperto(null)}><Icona nome="chiudi" misura={18} />Chiudi</button>
            <Fonte key={aperto.origine.refertoId} origine={aperto.origine} onAlterato={aggiorna} />
            {aperto.dato && <DettaglioDato dato={aperto.dato} />}
          </aside>
        )}
      </section>
      {modifica && (
        <NuovoPaziente paziente={paziente} onChiudi={() => setModifica(false)}
          onCreato={() => { setModifica(false); setMessaggio({ testo: "Dati del paziente salvati." }); setAperto(null); aggiorna(); }} />
      )}
      {elimina && (
        <EliminaPaziente paziente={paziente} onChiudi={() => setElimina(false)}
          onEliminato={() => vai("/pazienti", { state: { esito: `${paziente.cognome} ${paziente.nome} eliminato. Si può ripristinare in fondo all'elenco.` } })} />
      )}
      {daCopiare !== null && (
        <Dialogo titolo="Copia la sintesi" onChiudi={() => setDaCopiare(null)}>
          <p>Il browser non permette la copia automatica: il testo è già selezionato, premere Ctrl+C (Cmd+C sul Mac).</p>
          <textarea readOnly autoFocus rows={12} aria-label="Testo della sintesi" value={daCopiare} onFocus={(e) => e.target.select()} />
          <div className="azioni"><button type="button" onClick={() => setDaCopiare(null)}>Chiudi</button></div>
        </Dialogo>
      )}
    </>
  );
}

// ------------------------------------------------------------------ sintesi
function SchedaSintesi({ paziente, onApri, aperto, onImporta }: {
  paziente: VistaPaziente; onApri: (a: Aperto) => void; aperto: Aperto | null; onImporta: () => void;
}) {
  const { dati: sintesi, errore, ricarica } = useRisorsa<Sintesi>(paziente.sintesi ? `/pazienti/${paziente.id}/sintesi` : null);
  const [erroreDiscorsiva, setErroreDiscorsiva] = useState<string | null>(null);
  const [inCorso, setInCorso] = useState(false);

  if (!paziente.sintesi) {
    return (
      <div className="foglio vuoto">
        <p>La sintesi si compone da sola dopo l'import dei referti.</p>
        <button type="button" onClick={onImporta}>Vai ai referti</button>
      </div>
    );
  }
  if (errore) return <p className="errore" role="alert">{errore}</p>;
  if (!sintesi) return <p className="attesa">Caricamento della sintesi…</p>;
  if (sintesi.stato === "IN_ELABORAZIONE") return <p className="foglio vuoto">La sintesi compare qui al termine della lettura.</p>;
  if (sintesi.stato === "ERRORE_ELABORAZIONE") return <p className="foglio vuoto">Nessun dato da mostrare. I referti restano consultabili nella scheda Referti.</p>;

  async function discorsiva() {
    setInCorso(true);
    try {
      await api.post(`/sintesi/${sintesi!.id}/discorsiva`);
      await ricarica();
      setErroreDiscorsiva(null);
    } catch (e) {
      setErroreDiscorsiva((e as Error).message);
    } finally {
      setInCorso(false);
    }
  }
  const corrente = ["DA_VERIFICARE", "IN_VERIFICA", "VERIFICATA"].includes(sintesi.stato);
  const sezioni = (Object.keys(NOMI_SEZIONE) as Sezione[]).map((s) => [s, sintesi.righe.filter((r) => r.sezione === s)] as const);
  return (
    <div className="foglio sintesi">
      <div className="solo-stampa">
        <h1>Sintesi dei referti di {paziente.cognome} {paziente.nome}</h1>
        <p>Data di nascita {data(paziente.data_nascita)}, codice fiscale {paziente.codice_fiscale}</p>
        <p><strong>{sintesi.stato === "VERIFICATA" ? `Verificata da ${sintesi.verificata_da} il ${dataOra(sintesi.verificata_il)}` : `${avvisoSintesi(sintesi.stato)}. Non usare come documento.`}</strong></p>
        <p>Prototipo didattico con dati sintetici, non destinato all'uso clinico.</p>
      </div>
      <nav className="indice" aria-label="Sezioni della sintesi">
        {sezioni.map(([s, righe]) => (
          <button key={s} type="button" className={s === "VALORI_CRITICI" && righe.length ? "critica" : undefined} disabled={!righe.length}
            onClick={() => document.getElementById(s)?.scrollIntoView({ block: "start" })}>
            {INDICE_SEZIONI[s]} <span className="quanti">{righe.length}</span>
          </button>
        ))}
        <button type="button" className="stampa" onClick={() => window.print()}><Icona nome="stampa" misura={17} />Stampa</button>
      </nav>
      <p className="istruzione">Un clic su una riga mostra la frase o la riga del referto da cui proviene.</p>
      {sezioni.map(([s, righe]) => (
        <section key={s} id={s} className={`sezione ${s.toLowerCase()}${righe.length ? "" : " vuota"}`}>
          <h2>{NOMI_SEZIONE[s]}</h2>
          {righe.length ? <Righe righe={righe} onApri={onApri} aperto={aperto} /> : <p className="secondario">Nessuno.</p>}
        </section>
      ))}
      {corrente && (
        <section className="sezione discorsiva">
          <h2>Versione discorsiva</h2>
          <p className="secondario">
            Facoltativa, scritta dal servizio IA e controllata frase per frase. È un riassunto: il riferimento resta la sintesi qui sopra.
          </p>
          {sintesi.discorsiva.length > 0 && sintesi.modelli.discorsiva && (
            <p className="secondario">Testo scritto da: {nomeModello(sintesi.modelli.discorsiva)}.</p>
          )}
          {sintesi.discorsiva.length > 0 && <Discorso sintesi={sintesi} onApri={onApri} aperto={aperto} />}
          {erroreDiscorsiva && <p className="errore" role="alert">{erroreDiscorsiva}</p>}
          <button type="button" disabled={inCorso} onClick={discorsiva}>
            {inCorso ? "Attendere…" : sintesi.discorsiva.length ? "Genera di nuovo" : "Genera la versione discorsiva"}
          </button>
        </section>
      )}
      {sintesi.modelli.estrazione.length > 0 && (
        <p className="secondario piede">Referti di immagini letti da: {sintesi.modelli.estrazione.map(nomeModello).join(", ")}.</p>
      )}
      {sintesi.versioni_regole && <p className="secondario piede">Regole applicate: {sintesi.versioni_regole}. Soglie dimostrative.</p>}
    </div>
  );
}

/** Chi legge deve sapere se il testo viene da un modello vero o dalle risposte preparate per la demo. */
function nomeModello(m: string): string {
  return m === "risposte-registrate" ? "risposte di prova preparate dal gruppo, senza un modello" : `modello ${m}`;
}

/** Le frasi accettate come testo continuo, con un rimando numerato alla fonte di ogni dato (RF-SIN-07, RF-SIN-08). */
function Discorso({ sintesi, onApri, aperto }: { sintesi: Sintesi; onApri: (a: Aperto) => void; aperto: Aperto | null }) {
  const accettate = sintesi.discorsiva.filter((r) => !r.scartata);
  const omesse = sintesi.discorsiva.filter((r) => r.controlli_falliti === "omesso");
  const scartate = sintesi.discorsiva.filter((r) => r.scartata && r.controlli_falliti !== "omesso");
  const conParoleNuove = accettate.some((r) => r.parole_nuove?.length);
  const numeri = new Map<string, number>();
  for (const r of accettate) for (const d of r.dati) if (!numeri.has(d.id)) numeri.set(d.id, numeri.size + 1);
  // Un capoverso per gli esami del sangue e uno per i reperti.
  const capoversi: { tipo?: string; frasi: Riga[] }[] = [];
  for (const r of accettate) {
    const tipo = r.dati[0]?.tipo, ultimo = capoversi.at(-1);
    if (ultimo?.tipo === tipo && ultimo) ultimo.frasi.push(r);
    else capoversi.push({ tipo, frasi: [r] });
  }
  const tutti = new Set(sintesi.righe.flatMap((r) => r.dati.map((d) => d.id)));
  const citati = new Set(accettate.flatMap((r) => r.dati.map((d) => d.id)));
  return (
    <>
      {capoversi.length > 0 && (
        <div className="discorso">
          {capoversi.map(({ frasi }, i) => (
            <p key={i}>
              {frasi.map((r) => (
                <span key={r.id}>
                  <ConParoleNuove testo={r.testo} parole={r.parole_nuove ?? []} />
                  {r.dati.map((d) => (
                    <button key={d.id} type="button" className="rimando" aria-pressed={aperto?.dato?.id === d.id}
                      aria-label={`Fonte ${numeri.get(d.id)}: ${d.tipo === "VALORE" ? d.parametro : d.entita}`}
                      title={d.tipo === "VALORE" ? d.parametro : d.entita}
                      onClick={() => onApri({ origine: origineDelDato(d), dato: d })}>{numeri.get(d.id)}</button>
                  ))}{" "}
                </span>
              ))}
            </p>
          ))}
        </div>
      )}
      <p className="secondario">
        Un clic su un numero apre la fonte. {citati.size < tutti.size
          ? `Il testo cita ${citati.size} dati su ${tutti.size}: gli altri si leggono solo nella sintesi qui sopra.` : `Il testo cita tutti i ${tutti.size} dati della sintesi.`}
      </p>
      {conParoleNuove && <p className="secondario">Le parole <span className="parola-nuova">sottolineate</span> non vengono dai dati citati: controllarle.</p>}
      {omesse.length > 0 && (
        <>
          <h3>Dati importanti che il testo non riporta</h3>
          <p className="secondario">Valori critici e controlli consigliati non si possono tralasciare: li aggiunge RefertIA.</p>
          <Righe righe={omesse} onApri={onApri} aperto={aperto} />
        </>
      )}
      {scartate.length > 0 && (
        <>
          <h3>Frasi scartate dai controlli</h3>
          <p className="secondario">Al loro posto ci sono le righe della sintesi.</p>
          <Righe righe={scartate} onApri={onApri} aperto={aperto} />
        </>
      )}
    </>
  );
}

function ConParoleNuove({ testo, parole }: { testo: string; parole: string[] }) {
  if (!parole.length) return <>{testo}</>;
  const pezzi = testo.split(new RegExp(`(?<!\\p{L})(${parole.map((p) => p.replace(/[^\p{L}\p{N}_]/gu, "")).join("|")})(?!\\p{L})`, "giu"));
  return <>{pezzi.map((p, i) => (i % 2 ? <span key={i} className="parola-nuova">{p}</span> : p))}</>;
}

function Righe({ righe, onApri, aperto }: { righe: Riga[]; onApri: (a: Aperto) => void; aperto: Aperto | null }) {
  function apri(riga: HTMLElement, d: Dato) {
    onApri({ origine: origineDelDato(d), dato: d });
    // Aprendo la fonte la colonna si restringe: la riga scelta deve restare a schermo.
    requestAnimationFrame(() => riga.scrollIntoView({ block: "nearest" }));
  }
  return (
    <ul className="righe">
      {righe.map((r) => (
        <li key={r.id}>
          {r.dati.map((d, i) => (
            <button key={d.id} type="button" className="riga" aria-pressed={aperto?.dato?.id === d.id}
              title="Mostra il dato e la sua fonte nel referto" onClick={(e) => apri(e.currentTarget, d)}>
              {i === 0 && <span className="riga-testo"><TestoRiga testo={r.testo} /></span>}
              <span className="riga-stato">
                {d.tipo === "VALORE" ? <MiniIntervallo valore={d} /> : <Attributi dato={d} />}
                {d.origine === "MEDICO" && <span className="etichetta bene">inserito dal medico</span>}
                {d.stato === "CON_SEGNALAZIONI" && <span className="etichetta attenzione"><Icona nome="attenzione" misura={14} />controllo non superato</span>}
                {i === 0 && r.scartata && r.controlli_falliti !== "omesso" && <span className="etichetta neutro">frase dell'IA scartata ({r.controlli_falliti})</span>}
              </span>
              <Icona nome="avanti" misura={16} />
            </button>
          ))}
        </li>
      ))}
    </ul>
  );
}

// ------------------------------------------------------------------ referti
function SchedaReferti({ paziente, aperto, onApri, onChiudi, onInizio, onCambio }: {
  paziente: VistaPaziente; aperto: Aperto | null; onApri: (a: Aperto) => void; onChiudi: () => void; onInizio: () => void; onCambio: () => void;
}) {
  const [daTogliere, setDaTogliere] = useState<Referto | null>(null);
  const [daDatare, setDaDatare] = useState<Referto | null>(null);
  const [esitoTolto, setEsitoTolto] = useState<{ testo: string; errore?: boolean } | null>(null);
  const referti = paziente.referti.filter((r) => !r.escluso_il), tolti = paziente.referti.filter((r) => r.escluso_il);
  const inLettura = paziente.sintesi?.stato === "IN_ELABORAZIONE";
  const campo = useRef<HTMLInputElement>(null);
  const [inCorso, setInCorso] = useState(false);
  const [sopra, setSopra] = useState(false);
  const [esito, setEsito] = useState<{ importati: number; rifiutati: { nome: string; motivo: string }[]; errore?: string } | null>(null);

  async function importa(file: FileList | null) {
    if (!file?.length) return;
    const modulo = new FormData();
    for (const f of file) modulo.append("file", f);
    setInCorso(true);
    setEsitoTolto(null);
    onInizio();
    try {
      const r = await api.post<{ accettati: unknown[]; rifiutati: { nome: string; motivo: string }[] }>(`/pazienti/${paziente.id}/referti`, modulo);
      setEsito({ importati: r.accettati.length, rifiutati: r.rifiutati });
      onCambio();
    } catch (e) {
      const rifiutati = e instanceof ErroreApi ? (e.corpo.rifiutati as { nome: string; motivo: string }[] | undefined) : undefined;
      setEsito({ importati: 0, rifiutati: rifiutati ?? [], errore: rifiutati ? undefined : (e as Error).message });
    } finally {
      setInCorso(false);
      if (campo.current) campo.current.value = "";
    }
  }
  async function ripristina(r: Referto) {
    try {
      await api.post(`/pazienti/${paziente.id}/referti/${r.id}/ripristino`);
      setEsitoTolto({ testo: `${r.nome_file} è di nuovo nel fascicolo.` });
      onInizio();
      onCambio();
    } catch (e) {
      setEsitoTolto({ testo: (e as Error).message, errore: true });
    }
  }
  function rilascia(e: DragEvent) {
    e.preventDefault();
    setSopra(false);
    importa(e.dataTransfer.files);
  }
  return (
    <>
      <div className={`import${sopra ? " sopra" : ""}`} onDragOver={(e) => { e.preventDefault(); setSopra(true); }}
        onDragLeave={() => setSopra(false)} onDrop={rilascia}>
        <label>
          <span className="tondo"><Icona nome="carica" misura={26} /></span>
          <span className="import-testo"><strong>{referti.length ? "Aggiungi altri referti" : "Importa i referti del paziente"}</strong>
            <span>Trascina qui i file oppure fai clic per sceglierli. PDF, TXT, CSV o FHIR (JSON), anche più insieme.</span></span>
          <input ref={campo} type="file" multiple accept=".pdf,.txt,.csv,.json" disabled={inCorso} onChange={(e) => importa(e.target.files)} />
        </label>
        {inCorso && <p role="status">Invio dei file…</p>}
        {esito && (
          <div role="status">
            {esito.errore && <p className="errore">{esito.errore}</p>}
            {esito.importati > 0 && <p className="conferma">{esito.importati === 1 ? "Importato 1 referto." : `Importati ${esito.importati} referti.`}</p>}
            {esito.rifiutati.map((r) => <p key={r.nome} className="errore">{r.nome}: {r.motivo}.</p>)}
          </div>
        )}
      </div>
      {esitoTolto && <p className={esitoTolto.errore ? "errore" : "conferma"} role="status">{esitoTolto.testo}</p>}
      {referti.length > 0 && (
        <ul className="foglio elenco-referti">
          {referti.map((r) => (
            <VoceReferto key={r.id} referto={r} scelto={aperto?.origine.refertoId === r.id} onApri={() => onApri({ origine: { refertoId: r.id } })}
              rimedio={r.senza_data && <button type="button" disabled={inLettura} onClick={() => setDaDatare(r)}>Scrivi la data<span className="nascosto"> di {r.nome_file}</span></button>}>
              <button type="button" className="discreto" disabled={inLettura} onClick={() => setDaTogliere(r)}>
                <Icona nome="cestino" misura={18} />Togli<span className="nascosto"> {r.nome_file}</span>
              </button>
            </VoceReferto>
          ))}
        </ul>
      )}
      {tolti.length > 0 && (
        <details className="foglio tolti">
          <summary>Referti tolti <span className="quanti">{tolti.length}</span></summary>
          <ul className="elenco-referti">
            {tolti.map((r) => (
              <VoceReferto key={r.id} referto={r} scelto={aperto?.origine.refertoId === r.id} onApri={() => onApri({ origine: { refertoId: r.id } })}
                nota={`Tolto il ${dataOra(r.escluso_il)}. Motivo: ${r.motivo_esclusione}`}>
                <button type="button" className="discreto" disabled={inLettura} onClick={() => ripristina(r)}>
                  <Icona nome="ripeti" misura={18} />Ripristina<span className="nascosto"> {r.nome_file}</span>
                </button>
              </VoceReferto>
            ))}
          </ul>
        </details>
      )}
      {daDatare && (
        <ScriviData pazienteId={paziente.id} nascita={paziente.data_nascita} referto={daDatare} onChiudi={() => setDaDatare(null)}
          onScritta={() => { setEsitoTolto({ testo: `Data salvata: ${daDatare.nome_file} viene letto di nuovo.` }); setDaDatare(null); setEsito(null); onInizio(); onCambio(); }} />
      )}
      {daTogliere && (
        <TogliReferto pazienteId={paziente.id} referto={daTogliere} onChiudi={() => setDaTogliere(null)}
          onTolto={() => { setEsitoTolto({ testo: `${daTogliere.nome_file} tolto dal fascicolo.` }); setDaTogliere(null); setEsito(null); onChiudi(); onCambio(); }} />
      )}
    </>
  );
}

function VoceReferto({ referto: r, scelto, nota, rimedio, onApri, children }: {
  referto: Referto; scelto: boolean; nota?: string; rimedio?: ReactNode; onApri: () => void; children: ReactNode;
}) {
  return (
    <li className={scelto ? "scelto" : undefined}>
      <span className={`tipo ${r.tipo === "LABORATORIO" ? "laboratorio" : "imaging"}`} aria-hidden="true">{r.tipo === "LABORATORIO" ? "Lab" : r.tipo ? "Img" : "?"}</span>
      <span className="chi-e">
        <button type="button" className="testuale" onClick={onApri}>{r.esame ?? "Referto"}</button>
        <span className="secondario">{r.nome_file}</span>
      </span>
      <span>{data(r.data_esame)}</span>
      <StatoDelReferto stato={r.stato} />
      {children}
      {(nota ?? r.dettaglio_stato) && <span className="nota">{nota ?? r.dettaglio_stato}{rimedio}</span>}
    </li>
  );
}

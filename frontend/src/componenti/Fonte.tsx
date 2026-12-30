// Il referto originale con la frase o la riga di origine evidenziata (RF-REV-03, RF-CON-02, RF-COP-03).
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import { data, dataOra, NOMI_COPERTURA } from "../formato";
import type { Copertura, Dato, Elemento, Frase, RefertoAperto } from "../tipi";
import { useRisorsa } from "../uso";

export interface Origine { refertoId: string; frase?: number; riga?: number }

export function origineDelDato(d: Dato): Origine {
  return d.tipo === "REPERTO" ? { refertoId: d.referto.id, frase: d.frase } : { refertoId: d.referto.id, riga: d.riga };
}

export function origineDellElemento(e: Elemento): Origine {
  return e.dato ? origineDelDato(e.dato) : { refertoId: e.referto.id, frase: e.frase?.numero };
}

function TestoConFrasi({ referto, evidenziata }: { referto: RefertoAperto; evidenziata?: number }) {
  const testo = referto.testo ?? "";
  const pezzi: { testo: string; frase?: Frase }[] = [];
  let posizione = 0;
  for (const f of referto.frasi) {
    if (f.inizio > posizione) pezzi.push({ testo: testo.slice(posizione, f.inizio) });
    pezzi.push({ testo: testo.slice(f.inizio, f.fine), frase: f });
    posizione = f.fine;
  }
  pezzi.push({ testo: testo.slice(posizione) });
  return (
    <p className="testo-referto">
      {pezzi.map((p, i) => p.frase ? (
        <span key={i} data-frase={p.frase.numero} title={p.frase.dettaglio_copertura ?? undefined}
          className={`frase ${p.frase.copertura.toLowerCase()}${p.frase.numero === evidenziata ? " evidenziata" : ""}`}>
          {p.testo}
        </span>
      ) : <span key={i}>{p.testo}</span>)}
    </p>
  );
}

function Conteggio({ conteggio }: { conteggio: Partial<Record<Copertura, number>> }) {
  const stati = Object.entries(conteggio) as [Copertura, number][];
  if (!stati.length) return null;
  return (
    <ul className="conteggio" aria-label="Copertura delle frasi">
      {stati.map(([stato, quante]) => (
        <li key={stato}><span className={`campione ${stato.toLowerCase()}`} aria-hidden /> {quante} {NOMI_COPERTURA[stato]}</li>
      ))}
    </ul>
  );
}

export function Fonte({ origine, onAlterato }: { origine: Origine; onAlterato?: () => void }) {
  const { dati: referto, errore } = useRisorsa<RefertoAperto>(`/referti/${origine.refertoId}`);
  const [erroreFile, setErroreFile] = useState<string | null>(null);
  const contenitore = useRef<HTMLElement>(null);

  useEffect(() => {
    contenitore.current?.querySelector(".evidenziata")?.scrollIntoView({ block: "nearest" });
  }, [referto, origine.frase, origine.riga]);

  useEffect(() => {
    if (referto?.alterato) onAlterato?.();
  }, [referto?.alterato]);

  async function apriFile() {
    const scheda = window.open("", "_blank");
    try {
      const url = URL.createObjectURL(await api.file(`/referti/${origine.refertoId}/originale`));
      if (scheda) scheda.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (e) {
      scheda?.close();
      setErroreFile((e as Error).message);
    }
  }

  if (errore) return <p className="errore" role="alert">{errore}</p>;
  if (!referto) return <p className="attesa">Apertura del referto…</p>;
  return (
    <article className="fonte" ref={contenitore} aria-label="Referto originale">
      <header>
        <h2>{referto.esame ?? referto.nome_file}</h2>
        <p className="secondario">
          {data(referto.data_esame)}{referto.autore ? `, firmato da ${referto.autore}` : ""}
          {referto.data_firma ? ` il ${dataOra(referto.data_firma)}` : ""}
        </p>
        {referto.intestazione?.paziente && <p className="secondario">Nel file: {referto.intestazione.paziente}{referto.intestazione.codice_fiscale ? `, ${referto.intestazione.codice_fiscale}` : ", senza codice fiscale"}</p>}
        <p className="secondario">{referto.nome_file} <button type="button" className="testuale" onClick={apriFile}>Apri il file originale</button></p>
        {erroreFile && <p className="errore" role="alert">{erroreFile}</p>}
      </header>
      {referto.alterato ? (
        <p className="errore" role="alert">
          Questo referto è alterato: la sua impronta non è più quella registrata all'import. I suoi dati sono esclusi dalla sintesi.
        </p>
      ) : (
        <>
          {referto.dettaglio_stato && <p className="avviso">Attenzione: {referto.dettaglio_stato}.</p>}
          <Conteggio conteggio={referto.conteggio} />
          {referto.testo !== null && (referto.frasi.length
            ? <TestoConFrasi referto={referto} evidenziata={origine.frase} />
            : <pre className="testo-referto">{referto.testo}</pre>)}
          {referto.tabella && (
            <div className="scorrevole" tabIndex={0} role="region" aria-label="Tabella del referto">
              <table>
                <thead><tr><th>Riga</th>{referto.tabella.intestazioni.map((t) => <th key={t}>{t}</th>)}</tr></thead>
                <tbody>
                  {referto.tabella.righe.map((r) => (
                    <tr key={r.riga} className={r.riga === origine.riga ? "evidenziata" : undefined}>
                      <td className="secondario">{r.riga}</td>
                      {r.celle.map((c, i) => <td key={i}>{c}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {referto.testo === null && !referto.tabella && (
            <p className="avviso">Il contenuto non si può mostrare qui. Aprire il file originale.</p>
          )}
        </>
      )}
    </article>
  );
}

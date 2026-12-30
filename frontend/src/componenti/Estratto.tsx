// Il punto del referto da cui viene un elemento, con quel poco di testo che serve intorno (RF-REV-03).
import { data } from "../formato";
import type { Elemento, RefertoAperto } from "../tipi";

const NOMI_PARTE: Record<string, string> = { TECNICA: "Tecnica", REPERTI: "Reperti", CONCLUSIONI: "Conclusioni" };

export function Estratto({ elemento: e, referto }: { elemento: Elemento; referto: RefertoAperto }) {
  const d = e.dato;
  if (referto.alterato) return <p className="errore">Il file di questo referto non è più quello importato: i suoi dati sono fuori dalla sintesi.</p>;
  if (d?.tipo === "VALORE" && referto.tabella) {
    const righe = referto.tabella.righe;
    const i = righe.findIndex((r) => r.riga === d.riga);
    const vicine = righe.slice(Math.max(0, i - 1), i + 2);
    return (
      <div className="scorrevole" tabIndex={0} role="region" aria-label="Riga del referto">
        <table className="estratto-tabella">
          <thead><tr>{referto.tabella.intestazioni.map((t) => <th key={t}>{t}</th>)}</tr></thead>
          <tbody>{vicine.map((r) => <tr key={r.riga} className={r.riga === d.riga ? "evidenziata" : "vicina"}>{r.celle.map((c, n) => <td key={n}>{c}</td>)}</tr>)}</tbody>
        </table>
      </div>
    );
  }
  const numero = d?.tipo === "REPERTO" ? d.frase : e.frase?.numero;
  const frase = referto.frasi.find((f) => f.numero === numero);
  if (!frase && referto.stato === "COMPLETATA") return <ChiCompare referto={referto} />;
  if (!frase) return <p>{referto.dettaglio_stato ? `Non è stato possibile leggerlo: ${referto.dettaglio_stato}.` : "Il contenuto si vede nel referto completo."}</p>;
  const vicina = (n: number) => referto.frasi.find((f) => f.numero === n && f.sezione === frase.sezione)?.testo;
  const citazione = d?.tipo === "REPERTO" ? d.citazione : "";
  const inizio = citazione ? frase.testo.indexOf(citazione) : -1;
  const [prima, segnata, dopo] = inizio < 0 ? ["", frase.testo, ""]
    : [frase.testo.slice(0, inizio), citazione, frase.testo.slice(inizio + citazione.length)];
  return (
    <>
      {frase.sezione && <p className="parte">{NOMI_PARTE[frase.sezione]}</p>}
      <blockquote>
        {vicina(frase.numero - 1) && <span className="vicina">{vicina(frase.numero - 1)} </span>}
        {prima}<mark className="passata">{segnata}</mark>{dopo}
        {vicina(frase.numero + 1) && <span className="vicina"> {vicina(frase.numero + 1)}</span>}
      </blockquote>
      {d?.tipo === "REPERTO" && inizio < 0 && <p className="errore">L'IA ha citato «{citazione}», che in questa frase non c'è.</p>}
    </>
  );
}

/** Che cosa dice il file sul paziente: serve a decidere se il referto è davvero suo (RF-IMP-07). */
function ChiCompare({ referto }: { referto: RefertoAperto }) {
  const i = referto.intestazione;
  if (!i) return <pre className="testo-referto testa-referto">{(referto.testo ?? "").split("\n\n")[0] || "Nessuna intestazione."}</pre>;
  return (
    <dl className="chi-compare">
      <div><dt>Paziente</dt><dd>{i.paziente || "non scritto"}</dd></div>
      <div><dt>Codice fiscale</dt><dd>{i.codice_fiscale || "non scritto"}</dd></div>
      <div><dt>Data di nascita</dt><dd>{i.data_nascita ? data(i.data_nascita) : "non scritta"}</dd></div>
    </dl>
  );
}

export const nomeReferto = (r: { esame: string | null; nome_file: string; data_esame: string | null }) =>
  `${r.esame ?? r.nome_file}, ${data(r.data_esame)}`;

// Andamenti: un riquadro per parametro, con l'ultimo valore; scegliendone uno si vede il dettaglio (RF-CON-04).
import { useState } from "react";
import { data, intervallo, numero, risultato } from "../formato";
import type { Dato, Parametro, Valore } from "../tipi";
import { useRisorsa } from "../uso";
import { Attributi } from "./Etichette";
import { origineDelDato, type Origine } from "./Fonte";
import { Grafico } from "./Grafico";

/** Stato dell'ultimo valore in una parola: il colore da solo non basta. */
export function statoValore(v: Valore): { testo: string; tono: "critico" | "fuori" | "dentro" } {
  if (v.regole.some((r) => r.livello === "CRITICO")) return { testo: "critico", tono: "critico" };
  if (!v.fuori_intervallo) return { testo: v.range_min || v.range_max ? "nell'intervallo" : "senza intervallo", tono: "dentro" };
  const basso = v.range_min !== null && Number(v.valore) <= Number(v.range_min);
  return { testo: basso ? "basso" : "alto", tono: "fuori" };
}

/** «+0,9 da prima»; null se manca una misura con cui confrontare. */
export function scarto(serie: string[]): string | null {
  if (serie.length < 2) return null;
  const [prima, ultimo] = serie.slice(-2) as [string, string];
  const decimali = Math.max(...[prima, ultimo].map((x) => x.split(".")[1]?.length ?? 0));
  const d = Number(ultimo) - Number(prima);
  return d === 0 ? "come prima" : `${d > 0 ? "+" : "-"}${numero(Math.abs(d).toFixed(decimali))} da prima`;
}

function Traccia({ serie, tono }: { serie: string[]; tono: string }) {
  if (serie.length < 2) return <span className="traccia-vuota">una sola misura</span>;
  const n = serie.map(Number), min = Math.min(...n), max = Math.max(...n);
  const punti = n.map((v, i) => [4 + (i / (n.length - 1)) * 92, max === min ? 14 : 24 - ((v - min) / (max - min)) * 20] as const);
  const [x, y] = punti.at(-1)!;
  return (
    <svg className={`traccia ${tono}`} viewBox="0 0 100 28" width="100" height="28" aria-hidden="true">
      <polyline points={punti.map((p) => p.join(",")).join(" ")} /><circle cx={x} cy={y} r="3.5" />
    </svg>
  );
}

export function Andamenti({ id, onApri }: { id: string; onApri: (a: { origine: Origine; dato?: Dato }) => void }) {
  const { dati, errore } = useRisorsa<Parametro[]>(`/pazienti/${id}/parametri`);
  // Prima i critici, poi quelli fuori intervallo: è ciò che si viene a cercare.
  const peso = { critico: 0, fuori: 1, dentro: 2 };
  const parametri = dati && [...dati].sort((a, b) => peso[statoValore(a.ultimo).tono] - peso[statoValore(b.ultimo).tono]);
  const [scelto, setScelto] = useState<string | null>(null);
  const loinc = scelto ?? parametri?.[0]?.loinc ?? null;
  const { dati: andamento } = useRisorsa<{ nome: string; valori: Valore[] }>(loinc ? `/pazienti/${id}/andamento?loinc=${loinc}` : null);
  if (errore) return <p className="errore" role="alert">{errore}</p>;
  if (!parametri) return <p className="attesa">Caricamento…</p>;
  if (!parametri.length) return <p className="foglio vuoto">Nessun valore di laboratorio nel fascicolo.</p>;
  return (
    <>
      <div className="tessere" role="group" aria-label="Parametro da mostrare">
        {parametri.map((p) => {
          const stato = statoValore(p.ultimo), cambio = scarto(p.serie);
          return (
            <button key={p.loinc} type="button" aria-pressed={p.loinc === loinc} className={stato.tono} onClick={() => setScelto(p.loinc)}>
              <span className="tessera-nome">{p.nome}</span>
              <strong>{risultato(p.ultimo)}</strong>
              <span className="tessera-stato">{stato.testo}</span>
              <Traccia serie={p.serie} tono={stato.tono} />
              {cambio && <small>{cambio}</small>}
            </button>
          );
        })}
      </div>
      {andamento && (
        <>
          <Grafico nome={andamento.nome} valori={andamento.valori} />
          <div className="foglio">
            <table className="elenco impilabile">
              <caption className="nascosto">Misure di {andamento.nome}</caption>
              <thead><tr><th>Data</th><th>Valore</th><th>Intervallo</th><th>Segnalazioni</th><th>Fonte</th></tr></thead>
              <tbody>
                {andamento.valori.map((v) => (
                  <tr key={v.id}>
                    <td data-nome="Data">{data(v.referto.data_esame)}</td>
                    <td data-nome="Valore"><strong>{risultato(v)}</strong></td>
                    <td data-nome="Intervallo">{intervallo(v)}</td>
                    <td data-nome="Segnalazioni"><Attributi dato={v} /></td>
                    <td data-nome="Fonte"><button type="button" className="testuale" onClick={() => onApri({ origine: origineDelDato(v), dato: v })}>Apri la fonte<span className="nascosto"> del {data(v.referto.data_esame)}</span></button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </>
  );
}

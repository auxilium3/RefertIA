// Moduli per correggere un dato o aggiungerne uno non estratto (RF-REV-06, RF-REV-07).
import { useState, type FormEvent } from "react";
import { leggiNumero, minuscolo, numero } from "../formato";
import type { Certezza, Confronto, Polarita, Reperto, Valore } from "../tipi";

interface Base<T> { etichettaInvio: string; inCorso: boolean; onInvia: (dati: T) => void; onAnnulla: () => void }

export interface DatiReperto {
  entita: string; sede: string | null; polarita: Polarita; certezza: Certezza; confronto: Confronto | null;
  data_confronto: string | null; follow_up: string | null;
}

function Scelta<T extends string>({ nome, valore, voci, onCambia, vuota }: {
  nome: string; valore: T | ""; voci: readonly T[]; onCambia: (v: T | "") => void; vuota?: string;
}) {
  return (
    <label>{nome}
      <select value={valore} onChange={(e) => onCambia(e.target.value as T | "")}>
        {vuota && <option value="">{vuota}</option>}
        {voci.map((v) => <option key={v} value={v}>{minuscolo(v)}</option>)}
      </select>
    </label>
  );
}

export function ModuloReperto({ iniziale, suggerimento, etichettaInvio, inCorso, onInvia, onAnnulla }:
  Base<DatiReperto> & { iniziale?: Reperto; suggerimento?: string }) {
  const [entita, setEntita] = useState(iniziale?.entita ?? suggerimento ?? "");
  const [sede, setSede] = useState(iniziale?.sede ?? "");
  const [polarita, setPolarita] = useState<Polarita>(iniziale?.polarita ?? "PRESENTE");
  const [certezza, setCertezza] = useState<Certezza>(iniziale?.certezza ?? "CERTO");
  const [confronto, setConfronto] = useState<Confronto | "">(iniziale?.confronto ?? "");
  const [dataConfronto, setDataConfronto] = useState(iniziale?.data_confronto ?? "");
  const [followUp, setFollowUp] = useState(iniziale?.follow_up ?? "");

  function invia(e: FormEvent) {
    e.preventDefault();
    onInvia({
      entita: entita.trim(), sede: sede.trim() || null, polarita, certezza, confronto: confronto || null,
      data_confronto: confronto && dataConfronto ? dataConfronto : null, follow_up: followUp.trim() || null,
    });
  }
  return (
    <form className="modulo" onSubmit={invia}>
      <label className="larga">Che cosa<input required autoFocus value={entita} onChange={(e) => setEntita(e.target.value)} /></label>
      <label className="larga">Dove (facoltativo)<input value={sede} onChange={(e) => setSede(e.target.value)} /></label>
      <Scelta nome="C'è o non c'è" valore={polarita} voci={["PRESENTE", "ASSENTE"]} onCambia={(v) => v && setPolarita(v)} />
      <Scelta nome="Quanto è sicuro" valore={certezza} voci={["CERTO", "PROBABILE", "POSSIBILE"]} onCambia={(v) => v && setCertezza(v)} />
      <details className="larga altri-campi" open={!!(iniziale?.confronto || iniziale?.follow_up)}>
        <summary>Confronto con esami precedenti e controllo consigliato</summary>
        <div className="modulo">
          <Scelta nome="Rispetto a prima" valore={confronto} vuota="nessuno" voci={["NUOVO", "INVARIATO", "AUMENTATO", "RIDOTTO", "RISOLTO"]} onCambia={setConfronto} />
          <label>Data dell'esame precedente<input type="date" disabled={!confronto} value={dataConfronto} onChange={(e) => setDataConfronto(e.target.value)} /></label>
          <label className="larga">Controllo consigliato<input value={followUp} onChange={(e) => setFollowUp(e.target.value)} /></label>
        </div>
      </details>
      <div className="azioni larga">
        <button type="submit" className="principale" disabled={inCorso}>{etichettaInvio}</button>
        <button type="button" onClick={onAnnulla}>Annulla</button>
      </div>
    </form>
  );
}

export interface DatiValore {
  parametro: string; operatore: string | null; valore: string; unita: string; range_min: string | null; range_max: string | null; riga?: number;
}

export function ModuloValore({ iniziale, chiediRiga, etichettaInvio, inCorso, onInvia, onAnnulla }:
  Base<DatiValore> & { iniziale?: Valore; chiediRiga?: boolean }) {
  const [parametro, setParametro] = useState(iniziale?.parametro ?? "");
  const [operatore, setOperatore] = useState(iniziale?.operatore ?? "");
  const [valore, setValore] = useState(numero(iniziale?.valore ?? null));
  const [unita, setUnita] = useState(iniziale?.unita ?? "");
  const [minimo, setMinimo] = useState(numero(iniziale?.range_min ?? null));
  const [massimo, setMassimo] = useState(numero(iniziale?.range_max ?? null));
  const [riga, setRiga] = useState("");
  const [errore, setErrore] = useState<string | null>(null);

  function invia(e: FormEvent) {
    e.preventDefault();
    const letti = [valore, minimo, massimo].map((x) => (x.trim() ? leggiNumero(x) : ""));
    if (letti.includes(null) || !letti[0]) return setErrore("Scrivere i numeri come 4,8, senza unità.");
    setErrore(null);
    onInvia({
      parametro: parametro.trim(), operatore: operatore || null, valore: letti[0], unita: unita.trim(),
      range_min: letti[1] || null, range_max: letti[2] || null, ...(chiediRiga ? { riga: Number(riga) } : {}),
    });
  }
  return (
    <form className="modulo" onSubmit={invia}>
      <label className="larga">Parametro<input required autoFocus value={parametro} onChange={(e) => setParametro(e.target.value)} /></label>
      <label>Segno
        <select value={operatore} onChange={(e) => setOperatore(e.target.value)}>
          <option value="">nessuno</option><option value="<">&lt;</option><option value=">">&gt;</option>
        </select>
      </label>
      <label>Valore<input required inputMode="decimal" value={valore} onChange={(e) => setValore(e.target.value)} /></label>
      <label>Unità<input required value={unita} onChange={(e) => setUnita(e.target.value)} /></label>
      <label>Minimo<input inputMode="decimal" value={minimo} onChange={(e) => setMinimo(e.target.value)} /></label>
      <label>Massimo<input inputMode="decimal" value={massimo} onChange={(e) => setMassimo(e.target.value)} /></label>
      {chiediRiga && <label>Riga del referto<input required type="number" min={1} value={riga} onChange={(e) => setRiga(e.target.value)} /></label>}
      {errore && <p className="errore larga" role="alert">{errore}</p>}
      <div className="azioni larga">
        <button type="submit" className="principale" disabled={inCorso}>{etichettaInvio}</button>
        <button type="button" onClick={onAnnulla}>Annulla</button>
      </div>
    </form>
  );
}

// I tre passi del fascicolo (importa, rivedi, conferma) e l'azione da fare adesso.
import { useEffect, useState, type ReactNode } from "react";
import { api } from "../api";
import { dataOra } from "../formato";
import type { VistaPaziente } from "../tipi";
import { Icona } from "./Icona";

type Punto = "fatto" | "ora" | "dopo" | "problema";

export function Percorso({ paziente, azione, onFine }: { paziente: VistaPaziente; azione?: ReactNode; onFine: () => void }) {
  const s = paziente.sintesi;
  const referti = paziente.referti.filter((r) => !r.escluso_il);
  const daRivedere = s ? s.coda.totale - s.coda.decisi : 0;
  const passi: { nome: string; dettaglio: string; punto: Punto }[] = [
    {
      nome: "Importa",
      dettaglio: !referti.length ? "nessun referto" : referti.length === 1 ? "1 referto" : `${referti.length} referti`,
      punto: !referti.length || s?.stato === "IN_ELABORAZIONE" ? "ora" : s?.stato === "ERRORE_ELABORAZIONE" ? "problema" : "fatto",
    },
    { nome: "Rivedi", dettaglio: "gli elementi dubbi", punto: "dopo" },
    { nome: "Conferma", dettaglio: "e copia la sintesi", punto: "dopo" },
  ];
  if (s && ["DA_VERIFICARE", "IN_VERIFICA", "VERIFICATA"].includes(s.stato)) {
    passi[1] = {
      nome: "Rivedi", punto: daRivedere ? "ora" : "fatto",
      dettaglio: daRivedere ? `${s.coda.decisi} decisi su ${s.coda.totale}` : s.coda.totale ? `${s.coda.totale} decisi su ${s.coda.totale}` : "niente da rivedere",
    };
    if (!daRivedere) passi[2]!.punto = s.stato === "VERIFICATA" ? "fatto" : "ora";
    if (s.stato === "VERIFICATA") passi[2]!.dettaglio = "sintesi verificata";
  }
  if (s?.stato === "SCARTATA") passi[1] = { nome: "Rivedi", dettaglio: "sintesi scartata", punto: "problema" };
  return (
    <div className="percorso">
      <ol>
        {passi.map((p, i) => (
          <li key={p.nome} className={p.punto} aria-current={p.punto === "ora" ? "step" : undefined}>
            <span className="pallino" aria-hidden="true">{p.punto === "fatto" ? <Icona nome="spunta" misura={18} /> : p.punto === "problema" ? "!" : i + 1}</span>
            <span><strong>{p.nome}</strong><span>{p.dettaglio}</span></span>
          </li>
        ))}
      </ol>
      <div className="adesso">
        <Spiegazione paziente={paziente} daRivedere={daRivedere} onFine={onFine} />
        {azione}
      </div>
    </div>
  );
}

function Spiegazione({ paziente, daRivedere, onFine }: { paziente: VistaPaziente; daRivedere: number; onFine: () => void }) {
  const s = paziente.sintesi;
  if (!s) return <p>Il fascicolo è vuoto: per cominciare servono i referti.</p>;
  switch (s.stato) {
    case "IN_ELABORAZIONE": return <Avanzamento id={s.id} onFine={onFine} />;
    case "DA_VERIFICARE":
    case "IN_VERIFICA":
      return <p>{daRivedere === 1 ? "1 elemento da rivedere prima della conferma." : daRivedere ? `${daRivedere} elementi da rivedere prima della conferma.` : "Non manca nessuna decisione: si può confermare."}</p>;
    case "VERIFICATA": return <p>Verificata da {s.verificata_da} il {dataOra(s.verificata_il)}.</p>;
    case "SCARTATA": return <p>Scartata. Motivo: {s.motivo_scarto}</p>;
    case "ERRORE_ELABORAZIONE": return <p>Nessun referto è stato elaborato. Il motivo è nella scheda Referti.</p>;
    default: return <p />;
  }
}

function Avanzamento({ id, onFine }: { id: string; onFine: () => void }) {
  const [stato, setStato] = useState({ referti_pronti: 0, referti_totali: 0 });
  useEffect(() => {
    let attivo = true;
    async function interroga() {
      try {
        const a = await api.get<{ in_corso: boolean; referti_pronti: number; referti_totali: number }>(`/elaborazioni/${id}`);
        if (!attivo) return;
        setStato(a);
        if (!a.in_corso) return onFine();
      } catch { /* si riprova al prossimo giro */ }
      if (attivo) setTimeout(interroga, 1000);
    }
    interroga();
    return () => { attivo = false; };
  }, [id, onFine]);
  return (
    <p className="avanzamento" role="status">
      Lettura in corso: {stato.referti_pronti} referti su {stato.referti_totali}
      <progress max={stato.referti_totali || 1} value={stato.referti_pronti} />
    </p>
  );
}

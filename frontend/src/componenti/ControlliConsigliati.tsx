// Follow-up raccomandati, con la data calcolata e l'eventuale esame fatto dopo (RF-CON-05).
import { data } from "../formato";
import type { Dato, FollowUp } from "../tipi";
import { useRisorsa } from "../uso";
import { Attributi } from "./Etichette";
import { origineDelDato, type Origine } from "./Fonte";
import { Icona } from "./Icona";

const GIORNO = 86_400_000;

/** Quando è previsto il controllo rispetto a oggi, in parole. */
export function quando(scadenza: string | null, oggi = new Date()): { testo: string; passata: boolean } {
  if (!scadenza) return { testo: "Senza una scadenza scritta nel referto", passata: false };
  const giorni = Math.round((Date.parse(scadenza) - Date.UTC(oggi.getFullYear(), oggi.getMonth(), oggi.getDate())) / GIORNO);
  const previsto = `Previsto per il ${data(scadenza)}`;
  if (giorni < 0) return { testo: `${previsto}: data passata`, passata: true };
  if (giorni === 0) return { testo: `${previsto}: oggi`, passata: false };
  const tra = giorni === 1 ? "domani" : giorni < 60 ? `tra ${giorni} giorni` : `tra ${Math.round(giorni / 30.4)} mesi`;
  return { testo: `${previsto}: ${tra}`, passata: false };
}

/** Prima quelli da chiarire: data passata e nessun esame successivo; poi quelli in arrivo; per ultimi gli altri. */
const ordine = (r: FollowUp) => (r.esame_successivo ? 2 : quando(r.scadenza).passata ? 0 : 1);

export function ControlliConsigliati({ id, onApri }: { id: string; onApri: (a: { origine: Origine; dato?: Dato }) => void }) {
  const { dati, errore } = useRisorsa<FollowUp[]>(`/pazienti/${id}/follow-up`);
  if (errore) return <p className="errore" role="alert">{errore}</p>;
  if (!dati) return <p className="attesa">Caricamento…</p>;
  if (!dati.length) return <p className="foglio vuoto">Nessun follow-up raccomandato nei referti.</p>;
  return (
    <>
      <ul className="foglio righe follow-up">
        {[...dati].sort((a, b) => ordine(a) - ordine(b)).map((r) => {
          const scadenza = quando(r.scadenza);
          return (
            <li key={r.id}>
              <button type="button" className="riga" onClick={() => onApri({ origine: origineDelDato(r), dato: r })}>
                <span className="riga-testo"><strong>{r.follow_up}</strong><span className="riga-origine">, raccomandato nel referto {r.referto.esame} del {data(r.referto.data_esame)}</span></span>
                <span className="attributi">
                  <span className={`etichetta ${scadenza.passata && !r.esame_successivo ? "attenzione" : "neutro"}`}><Icona nome="calendario" misura={15} />{scadenza.testo}</span>
                  {r.esame_successivo && <span className="etichetta neutro">Esame successivo in fascicolo: {r.esame_successivo.esame} del {data(r.esame_successivo.data_esame)}</span>}
                </span>
                <q>{r.testo_frase}</q>
                <Attributi dato={r} />
              </button>
            </li>
          );
        })}
      </ul>
      <p className="secondario">Le date sono un conto sul calendario a partire dal referto. RefertIA non sa se un controllo è stato fatto altrove.</p>
    </>
  );
}

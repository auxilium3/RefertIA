import { avvisoSintesi, intervallo, minuscolo, nomeConfronto, NOMI_ORIGINE, NOMI_STATO_REFERTO, NOMI_VERIFICA } from "../formato";
import { Icona } from "./Icona";
import type { Dato, StatoReferto, StatoSintesi } from "../tipi";

const TONO_SINTESI: Record<StatoSintesi, string> = {
  IN_ELABORAZIONE: "neutro", DA_VERIFICARE: "attenzione", IN_VERIFICA: "attenzione", VERIFICATA: "bene",
  SCARTATA: "neutro", OBSOLETA: "neutro", ERRORE_ELABORAZIONE: "critico",
};

export function StatoDellaSintesi({ stato }: { stato: StatoSintesi }) {
  return <span className={`etichetta ${TONO_SINTESI[stato]}`}>{avvisoSintesi(stato)}</span>;
}

export function StatoDelReferto({ stato }: { stato: StatoReferto }) {
  const tono = stato === "COMPLETATA" ? "piana" : stato === "IN_CORSO" ? "neutro" : "critico";
  return <span className={`etichetta ${tono}`}>{NOMI_STATO_REFERTO[stato]}</span>;
}

/** Polarità e certezza sono visibili ovunque compaia un reperto (RNF-SAF-01). */
export function Attributi({ dato }: { dato: Dato }) {
  if (dato.tipo === "VALORE") {
    return (
      <span className="attributi">
        {dato.regole.map((r) => (
          <span key={r.codice} className={`etichetta ${r.livello === "CRITICO" ? "critico" : "attenzione"}`}>
            {r.livello === "CRITICO" ? "critico" : "variazione rilevante"}, regola {r.codice}, versione {r.versione}
          </span>
        ))}
        {dato.fuori_intervallo && <span className="etichetta neutro">fuori intervallo {intervallo(dato)}</span>}
      </span>
    );
  }
  return (
    <span className="attributi">
      <span className={`etichetta ${dato.polarita === "ASSENTE" ? "assente" : "presente"}`}>{minuscolo(dato.polarita)}</span>
      <span className={`etichetta ${dato.certezza === "CERTO" ? "piana" : "attenzione"}`}>{minuscolo(dato.certezza)}</span>
      {dato.confronto && <span className="etichetta neutro">{nomeConfronto(dato.confronto)}</span>}
    </span>
  );
}

const SEGNO = { FALLITA: "fallita", DISCORDANZA: "discordanza" } as const;

/** Origine, esito delle verifiche e regola applicata (RF-CON-03). */
export function DettaglioDato({ dato }: { dato: Dato }) {
  return (
    <section className="dettaglio" aria-label="Origine e controlli del dato">
      <h3>Come è stato controllato</h3>
      <dl>
        <div><dt>Letto da</dt><dd>{NOMI_ORIGINE[dato.origine]}</dd></div>
        {dato.tipo === "REPERTO" && dato.sede && <div><dt>Sede</dt><dd>{dato.sede}</dd></div>}
        {dato.tipo === "REPERTO" && dato.follow_up && <div><dt>Follow-up</dt><dd>{dato.follow_up}</dd></div>}
        {dato.tipo === "VALORE" && <div><dt>Intervallo</dt><dd>{intervallo(dato)}</dd></div>}
      </dl>
      <ul className="controlli">
        {dato.verifiche.map((v) => (
          <li key={v.tipo} className={v.esito === "SUPERATA" ? "esito-bene" : "esito-male"}>
            <Icona nome={v.esito === "SUPERATA" ? "spunta" : "attenzione"} misura={16} />
            <span>{NOMI_VERIFICA[v.tipo] ?? v.tipo}{v.esito === "SUPERATA" ? <span className="nascosto">: superata</span> : `, ${SEGNO[v.esito]}: ${v.dettaglio ?? ""}`}</span>
          </li>
        ))}
      </ul>
      {dato.tipo === "VALORE" && dato.regole.length > 0 && <Attributi dato={dato} />}
    </section>
  );
}

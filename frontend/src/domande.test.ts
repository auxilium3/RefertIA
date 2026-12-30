import { describe, expect, it } from "vitest";
import { descrivi, diversi, domanda, lettura, perche, risposte, secondoIlControllo } from "./domande";
import type { Elemento, Reperto } from "./tipi";

const reperto = {
  tipo: "REPERTO", entita: "lesioni pleuro-parenchimali", sede: null, polarita: "PRESENTE", certezza: "CERTO", confronto: null, data_confronto: null,
  follow_up: null, verifiche: [{ tipo: "V3", esito: "DISCORDANZA", dettaglio: "differenza su polarità" }],
  analizzatore: { polarita: "ASSENTE", certezza: "CERTO", confronto: null, espressione: "non si apprezzano" },
} as unknown as Reperto;
const elemento = (parti: object) => ({ motivo: "motivo", dato: null, frase: null, referto: { tipo: "IMAGING", stato: "COMPLETATA" }, ...parti }) as unknown as Elemento;

describe("domande della revisione", () => {
  it("mette a confronto le due letture (RF-VER-05)", () => {
    const e = elemento({ dato: reperto });
    expect(diversi(reperto)).toEqual(["polarita"]);
    expect(domanda(e)).toBe("Quale delle due è giusta?");
    expect([descrivi(reperto, ["polarita"]), descrivi(reperto.analizzatore!, ["polarita"])]).toEqual(["Presente", "Assente"]);
    expect(secondoIlControllo(reperto)).toMatchObject({ entita: "lesioni pleuro-parenchimali", polarita: "ASSENTE", certezza: "CERTO" });
  });
  it("non propone due letture quando concordano", () => {
    const concorde = { ...reperto, verifiche: [], certezza: "PROBABILE", confronto: "NUOVO", follow_up: "controllo a 6 mesi" } as Reperto;
    expect(diversi(concorde)).toEqual([]);
    expect(perche(elemento({ dato: concorde }))).toHaveLength(3);
  });
  it("offre sempre le tre decisioni previste (RF-REV-04)", () => {
    const decisioni = (e: Elemento) => risposte(e).map((r) => r.decisione).sort();
    const tutte = ["CONFERMO", "CORREGGO", "NON_PERTINENTE"];
    expect(decisioni(elemento({ dato: { ...reperto, verifiche: [] } }))).toEqual(tutte);
    expect(decisioni(elemento({ frase: { testo: "x", copertura: "NON_COPERTA" } }))).toEqual(tutte);
    // Un referto non letto non ha righe a cui collegare un dato nuovo.
    expect(decisioni(elemento({ referto: { tipo: null, stato: "NON_INTERPRETATO" } }))).toEqual(["CONFERMO", "NON_PERTINENTE"]);
  });
  it("spiega che cosa manca in una frase", () => {
    const e = elemento({ frase: { testo: "x", copertura: "PARZIALE", dettaglio_copertura: "non estratto: follow-up raccomandato" } });
    expect(lettura(e)).toBe("Manca qualcosa");
    expect(perche(e)).toEqual(["Da questa frase non è stato ricavato: follow-up raccomandato."]);
  });
});

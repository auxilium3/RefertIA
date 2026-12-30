import { describe, expect, it } from "vitest";
import { codiceDiProva } from "./codice";
import { posizione } from "./componenti/MiniIntervallo";
import { avvisoSintesi, corrisponde, data, dataOra, eta, intervallo, leggiNumero, numero, percento, risultato, senzaIdentificativi } from "./formato";
import type { Valore } from "./tipi";

const valore = { parametro: "Potassio", valore: "6.8", unita: "mmol/L", operatore: null, range_min: "3.5", range_max: "5.0" } as Valore;

describe("formati italiani", () => {
  it("mostra date e orari", () => {
    expect(data("2026-11-14")).toBe("14/11/2026");
    expect(data(null)).toBe("data non indicata");
    expect(dataOra("2026-11-14T09:10:00")).toBe("14/11/2026 09:10");       // data di firma, già locale
    expect(dataOra("2026-11-14T09:10:00+00:00")).toBe("14/11/2026 10:10"); // istante del server
  });
  it("conserva i decimali così come sono nel referto", () => {
    expect(numero("1.0")).toBe("1,0");
    expect(risultato(valore)).toBe("6,8 mmol/L");
    expect(risultato({ ...valore, operatore: "<", valore: "0.5", unita: "mg/L" })).toBe("< 0,5 mg/L");
    expect(risultato({ ...valore, parametro: "INR", valore: "1.1", unita: "INR" })).toBe("1,1");
  });
  it("mostra gli intervalli con uno o due estremi", () => {
    expect(intervallo(valore)).toBe("3,5-5,0");
    expect(intervallo({ range_min: null, range_max: "5.0" })).toBe("< 5,0");
    expect(intervallo({ range_min: null, range_max: null })).toBe("non indicato");
  });
  it("accetta virgola e punto, rifiuta il resto", () => {
    expect(leggiNumero(" 4,8 ")).toBe("4.8");
    expect(leggiNumero("4.8")).toBe("4.8");
    for (const errato of ["", "alto", "1.234,5", "-3", "4,8 mmol/L"]) expect(leggiNumero(errato)).toBeNull();
  });
  it("calcola l'età in anni compiuti", () => {
    const oggi = new Date(2026, 11, 28);
    expect(eta("1958-05-14", oggi)).toBe("68 anni");
    expect(eta("1980-12-29", oggi)).toBe("45 anni");
    expect(eta("2026-10-28", oggi)).toBe("2 mesi");
  });
  it("cerca i pazienti per nome, cognome e codice", () => {
    const p = { id: "1", nome: "Mario", cognome: "Rossi", codice_fiscale: "RSSMRA58E14X000T", data_nascita: "1958-05-14" };
    for (const testo of ["", "mario ros", "ROSSI Mario", "rssmra"]) expect(corrisponde(p, testo)).toBe(true);
    expect(corrisponde(p, "verdi")).toBe(false);
  });
  it("genera codici fiscali di prova con la forma giusta (RF-PAZ-01)", () => {
    expect(codiceDiProva("Rossi", "Mario", "1958-05-14", 0)).toBe("RSSMRA58E14X000X");
    expect(codiceDiProva("Fo", "Niccolò", "2001-12-03", 0.4567)).toBe("FOXNCL01T03X456X");
    expect(codiceDiProva("D'Amico", "Gianfranco", "1990-01-31", 0.9999)).toBe("DMCGFR90A31X999X");
  });
  it("colloca un valore rispetto al suo intervallo", () => {
    expect(posizione({ valore: "4.25", range_min: "3.5", range_max: "5.0" })).toBeCloseTo(0.5);
    expect(posizione({ valore: "40", range_min: "3.5", range_max: "5.0" })).toBe(1);
    expect(posizione({ valore: "2.5", range_min: null, range_max: "5.0" })).toBeCloseTo(0.5);
    expect(posizione({ valore: "1", range_min: null, range_max: null })).toBeNull();
  });
  it("distingue lo zero dall'assenza di dati", () => {
    expect(percento(0)).toMatch(/^0/);
    expect(percento(null)).toBe("nessun dato");
  });
  it("avvisa finché la sintesi non è verificata (RF-SIN-04)", () => {
    expect(avvisoSintesi("DA_VERIFICARE")).toContain("non verificata");
    expect(avvisoSintesi("IN_VERIFICA")).toContain("non verificata");
    expect(avvisoSintesi("VERIFICATA")).toBe("Verificata");
    expect(avvisoSintesi("OBSOLETA")).toBe("Obsoleta");
  });
  it("nel registro nasconde gli identificativi interni", () => {
    const id = "e1239380-abfe-4c38-a8ea-8cbad31a5c76";
    expect(senzaIdentificativi(`elemento ${id}: frase 4 (08_tc-torace.pdf)`)).toBe("frase 4 (08_tc-torace.pdf)");
    expect(senzaIdentificativi(`sintesi ${id} del paziente RSSMRA58E14X000T`)).toBe("sintesi del paziente RSSMRA58E14X000T");
    expect(senzaIdentificativi("regola LAB-K-02 v1.1")).toBe("regola LAB-K-02 v1.1");
  });
});

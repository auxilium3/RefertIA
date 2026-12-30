import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { domanda, dubbioSulReferto, perche, risposte } from "../domande";
import type { Elemento, Valore } from "../tipi";
import { scarto, statoValore } from "./Andamenti";
import { CampoPassword } from "./CampoPassword";
import { quando } from "./ControlliConsigliati";
import { Riparo } from "./Riparo";
import { TestoRiga } from "./TestoRiga";

afterEach(cleanup);
const valore = (parti: object) => ({ valore: "4.2", range_min: "3.5", range_max: "5.0", fuori_intervallo: false, regole: [], ...parti }) as unknown as Valore;

describe("andamenti e controlli consigliati", () => {
  it("dice in parole lo stato dell'ultimo valore (RF-CON-04)", () => {
    expect(statoValore(valore({})).testo).toBe("nell'intervallo");
    expect(statoValore(valore({ valore: "3.0", fuori_intervallo: true })).testo).toBe("basso");
    expect(statoValore(valore({ valore: "6.0", fuori_intervallo: true })).testo).toBe("alto");
    expect(statoValore(valore({ valore: "6.8", fuori_intervallo: true, regole: [{ livello: "CRITICO" }] })).testo).toBe("critico");
    expect(statoValore(valore({ range_min: null, range_max: null })).testo).toBe("senza intervallo");
  });
  it("calcola la differenza senza errori di arrotondamento", () => {
    expect(scarto(["1.6", "2.5"])).toBe("+0,9 da prima");
    expect(scarto(["0.3", "0.1"])).toBe("-0,2 da prima");
    expect(scarto(["5", "5.0"])).toBe("come prima");
    expect(scarto(["5"])).toBeNull();
  });
  it("confronta la data prevista con oggi (RF-CON-05)", () => {
    const oggi = new Date(2026, 11, 29, 23, 50);
    expect(quando("2026-09-12", oggi)).toEqual({ testo: "Previsto per il 12/09/2026: data passata", passata: true });
    expect(quando("2026-12-29", oggi)).toMatchObject({ testo: "Previsto per il 29/12/2026: oggi", passata: false });
    expect(quando("2026-12-30", oggi).testo).toContain("domani");
    expect(quando("2027-06-29", oggi).testo).toContain("tra 6 mesi");
    expect(quando(null, oggi).testo).toContain("Senza una scadenza");
  });
});

describe("revisione di un referto dubbio (RF-IMP-07)", () => {
  const e = (motivo: string, stato = "COMPLETATA") => ({ motivo, dato: null, frase: null, referto: { tipo: "LABORATORIO", stato } }) as unknown as Elemento;
  it("chiede se va tenuto quando può essere un doppione o di un altro (RF-IMP-07)", () => {
    const doppione = e("ha lo stesso contenuto di «a.csv»: può essere un doppione");
    expect(dubbioSulReferto(doppione)).toBe(true);
    expect(domanda(doppione)).toContain("va tenuto");
    expect(risposte(doppione).map((r) => r.decisione)).toEqual(["CONFERMO"]);
  });
  it("una riga illeggibile non è un dubbio sull'identità", () => {
    const parziale = e("letti 4 valori su 5 righe: controllare la riga 3");
    expect(dubbioSulReferto(parziale)).toBe(false);
    expect(risposte(parziale).map((r) => r.decisione)).toContain("CORREGGO");
    const entrambi = e("letto 1 valore su 2 righe: controllare la riga 2; il nome nel referto non corrisponde");
    expect(perche(entrambi)).toHaveLength(2);
    expect(risposte(entrambi).map((r) => r.decisione)).toEqual(["CONFERMO", "CORREGGO"]);
  });
  it("un referto non letto si conferma dopo averlo letto", () => {
    expect(domanda(e("referto non interpretato: manca la data", "NON_INTERPRETATO"))).toBe("Hai letto l'originale?");
  });
});

describe("componenti nuovi", () => {
  it("mette in evidenza il dato senza cambiare il testo della riga", () => {
    const testo = "Fuori intervallo (alto): creatinina 2,5 mg/dL (14/11/2026); variazione rilevante da 1,0 del 10/11/2026, regola LAB-CREA-V01 v1.0";
    const { container } = render(<TestoRiga testo={testo} />);
    expect(container.textContent).toBe(testo);
    expect(container.querySelector("strong")!.textContent).toBe("creatinina 2,5 mg/dL");
    cleanup();
    expect(render(<TestoRiga testo="Riga senza data" />).container.textContent).toBe("Riga senza data");
  });
  it("mostra e nasconde la password (RF-AUT-05)", async () => {
    render(<CampoPassword etichetta="Password" autoComplete="off" valore="segreta" onCambia={() => {}} />);
    const campo = screen.getByLabelText("Password") as HTMLInputElement;
    expect(campo.type).toBe("password");
    await userEvent.click(screen.getByText("Mostra"));
    expect(campo.type).toBe("text");
  });
  it("una pagina che si interrompe mostra un messaggio", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    const Rotta = () => { throw new Error("guasto"); };
    render(<Riparo><Rotta /></Riparo>);
    expect(screen.getByRole("alert").textContent).toContain("Ricarica la pagina");
  });
});

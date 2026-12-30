import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Reperto } from "../tipi";
import { Attributi } from "./Etichette";
import { Grafico } from "./Grafico";
import { ModuloReperto, ModuloValore } from "./ModuliDato";

afterEach(cleanup);
const reperto = {
  tipo: "REPERTO", entita: "lesioni focali", sede: null, polarita: "PRESENTE", certezza: "POSSIBILE", confronto: "NUOVO", data_confronto: null, follow_up: null,
} as Reperto;

describe("componenti", () => {
  it("mostra sempre polarità e certezza (RNF-SAF-01)", () => {
    render(<Attributi dato={reperto} />);
    for (const testo of ["presente", "possibile", "nuovo"]) expect(screen.getByText(testo)).toBeTruthy();
  });
  it("invia la correzione di un reperto (RF-REV-06)", async () => {
    const invia = vi.fn();
    render(<ModuloReperto iniziale={reperto} etichettaInvio="Salva la correzione" inCorso={false} onInvia={invia} onAnnulla={() => {}} />);
    await userEvent.selectOptions(screen.getByLabelText("C'è o non c'è"), "ASSENTE");
    await userEvent.click(screen.getByText("Salva la correzione"));
    expect(invia).toHaveBeenCalledWith({ ...{ entita: "lesioni focali", sede: null, confronto: "NUOVO", data_confronto: null, follow_up: null }, polarita: "ASSENTE", certezza: "POSSIBILE" });
  });
  it("non invia un valore che non è un numero", async () => {
    const invia = vi.fn();
    render(<ModuloValore etichettaInvio="Aggiungi" inCorso={false} chiediRiga onInvia={invia} onAnnulla={() => {}} />);
    await userEvent.type(screen.getByLabelText("Parametro"), "Piastrine");
    await userEvent.type(screen.getByLabelText("Unità"), "10^3/µL");
    await userEvent.type(screen.getByLabelText("Riga del referto"), "2");
    await userEvent.type(screen.getByLabelText("Valore"), "dodici");
    await userEvent.click(screen.getByText("Aggiungi"));
    expect(invia).not.toHaveBeenCalled();
    await userEvent.clear(screen.getByLabelText("Valore"));
    await userEvent.type(screen.getByLabelText("Valore"), "12,5");
    await userEvent.click(screen.getByText("Aggiungi"));
    expect(invia).toHaveBeenCalledWith(expect.objectContaining({ valore: "12.5", riga: 2, range_min: null }));
  });
  it("disegna l'andamento solo con almeno due misure", () => {
    const misura = (id: string, valore: string, giorno: string) => ({
      id, tipo: "VALORE", parametro: "Creatinina", valore, unita: "mg/dL", operatore: null, range_min: "0.7", range_max: "1.2", regole: [],
      referto: { id, data_esame: giorno, esame: null, nome_file: "" },
    }) as never;
    const { container, rerender } = render(<Grafico nome="Creatinina" valori={[misura("a", "1.0", "2026-11-10")]} />);
    expect(container.querySelector("svg")).toBeNull();
    rerender(<Grafico nome="Creatinina" valori={[misura("a", "1.0", "2026-11-10"), misura("b", "1.6", "2026-11-13")]} />);
    expect(container.querySelectorAll("circle")).toHaveLength(2);
  });
});

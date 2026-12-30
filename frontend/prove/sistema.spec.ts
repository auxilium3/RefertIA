import { expect, test, type Page } from "@playwright/test";
import { readdirSync } from "node:fs";
import { join } from "node:path";

const PASSWORD = process.env.PASSWORD_DEMO ?? "refertia-demo";
const REFERTI = join(import.meta.dirname, "..", "..", "dati-test", "referti");
const cartella = (nome: string) => readdirSync(join(REFERTI, nome)).sort().map((f) => join(REFERTI, nome, f));

async function accedi(page: Page, username: string, password = PASSWORD) {
  await page.goto("/");
  await expect(page.getByText("Prototipo didattico")).toBeVisible();
  await page.getByLabel("Nome utente").fill(username);
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Accedi" }).click();
  await expect(page.getByRole("button", { name: "Esci" })).toBeVisible();
}

test("il medico importa, revisiona, conferma e copia la sintesi (RF-REV-03, RF-REV-08, RF-SIN-05, RNF-USA-02)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Rossi Mario" }).click();
  await page.getByRole("button", { name: /^Referti/ }).click();
  // Le prove partono da un database vuoto: docker compose down -v, poi docker compose up --wait.
  await expect(page.getByText("Il fascicolo è vuoto"), "database non vuoto").toBeVisible();
  await page.locator("input[type=file]").setInputFiles(cartella("paziente-01"));
  await expect(page.getByText("Importati 8 referti.")).toBeVisible();
  await expect(page.getByText("sintesi non verificata")).toBeVisible({ timeout: 30_000 });

  await page.getByRole("button", { name: "Sintesi", exact: true }).click();
  await expect(page.getByText("Critico: potassio 6,8 mmol/L")).toBeVisible();
  await expect(page.locator(".sezione h2").first()).toHaveText("Valori critici");
  await expect(page.getByRole("button", { name: "Copia nel diario clinico" })).toHaveCount(0);

  // Dalla sintesi alla fonte con una sola azione (RNF-USA-02).
  await page.getByText("Follow-up: controllo a 12 mesi").click();
  await expect(page.locator(".frase.evidenziata")).toContainText("si consiglia controllo a 12 mesi");
  await expect(page.getByText("V3 Interpretazione")).toBeVisible();

  await page.getByRole("button", { name: "Inizia la revisione" }).click();
  await expect(page.getByText("0 decisi su 14")).toBeVisible();

  // Domanda 1: valore critico, con la riga del referto già evidenziata accanto al dato.
  await expect(page.getByText("Domanda 1 di 14")).toBeVisible();
  await expect(page.locator(".estratto-tabella .evidenziata")).toContainText("6,8");
  await page.getByRole("button", { name: "Sì, confermo" }).click();

  // Domanda 2: due letture diverse. Si apre il referto intero e si sceglie quella giusta.
  await expect(page.getByText("Domanda 2 di 14")).toBeVisible();
  await expect(page.locator(".confronto mark")).toContainText("Non si apprezzano lesioni pleuro-parenchimali");
  await page.getByRole("button", { name: "Vedi tutto il referto" }).click();
  await expect(page.locator("dialog .frase.evidenziata")).toContainText("Non si apprezzano");
  await page.getByRole("button", { name: "Chiudi" }).click();
  await expect(page.getByRole("button", { name: /^Presente/ })).toBeVisible();
  await page.getByRole("button", { name: /^Assente.*non si apprezzano/ }).click();

  // Domanda 3: frase dimenticata dal servizio IA. Il medico aggiunge il reperto.
  await expect(page.getByText("Da questa frase non è stato ricavato nulla.")).toBeVisible();
  await page.getByRole("button", { name: /^Sì, aggiungo/ }).click();
  await page.getByLabel("Che cosa").fill("Versamento pleurico sinistro");
  await page.getByRole("button", { name: "Salva e continua" }).click();

  // Si può saltare: nel riepilogo la conferma resta bloccata finché manca una decisione.
  await expect(page.getByText("Domanda 4 di 14")).toBeVisible();
  await page.getByRole("button", { name: "Salta per ora" }).click();
  await expect(page.getByText("Domanda 5 di 14")).toBeVisible();
  await page.getByRole("button", { name: "Riepilogo" }).click();
  const conferma = page.getByRole("button", { name: "Conferma la sintesi" });
  await expect(page.getByText("Mancano 11 decisioni")).toBeVisible();
  await expect(conferma).toBeDisabled();
  await page.getByRole("button", { name: "Continua" }).click();
  for (let decisi = 3; decisi < 14; decisi++) {
    await expect(page.getByText(`${decisi} decisi su 14`)).toBeVisible();
    await page.getByRole("button", { name: "Sì, confermo" }).click();
  }
  await expect(page.getByText("Hai finito")).toBeVisible();
  await conferma.click();
  await expect(page.getByText(/Verificata da medico.reparto il/).first()).toBeVisible();
  await expect(page.getByText("non verificata")).toHaveCount(0);
  await expect(page.getByText("Assente: lesioni pleuro-parenchimali").first()).toBeVisible();
  await page.getByRole("button", { name: "Copia nel diario clinico" }).click();
  await expect(page.getByText("Sintesi copiata")).toBeVisible();
});

test("andamento, follow-up e formato rifiutato (RF-CON-04, RF-CON-05, RF-IMP-02)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Rossi Mario" }).click();
  await page.getByRole("button", { name: "Andamenti" }).click();
  await page.getByRole("button", { name: /^Creatinina/ }).click();
  await expect(page.locator(".grafico circle")).toHaveCount(3);
  await page.getByRole("button", { name: "Follow-up" }).click();
  await expect(page.getByText("controllo a 12 mesi", { exact: true })).toBeVisible();
  await expect(page.getByText(/Previsto per il 12\/09\/2026/)).toBeVisible();
  await expect(page.getByText("Esame successivo in fascicolo: TC torace del 15/11/2026").first()).toBeVisible();
  await page.getByRole("button", { name: /^Referti/ }).click();
  await page.locator("input[type=file]").setInputFiles(cartella("paziente-04").filter((f) => f.endsWith(".docx")));
  await expect(page.getByText("formati ammessi: PDF, TXT, CSV, FHIR")).toBeVisible();
});

test("il responsabile clinico vede regole, indicatori e registro (RF-AUT-02, RF-AUD-03, RF-AUD-04)", async ({ page }) => {
  await accedi(page, "responsabile.laboratorio");
  await expect(page.getByRole("link", { name: "Pazienti" })).toHaveCount(0);
  await expect(page.getByRole("row", { name: /LAB-K-02 v1.1.*in vigore/ })).toBeVisible();
  await page.getByRole("link", { name: "Registro e indicatori" }).click();
  await page.getByLabel("Azione").selectOption("DECISIONE");
  await expect(page.getByText(/decisione: CORREGGO; fonte aperta/).first()).toBeVisible();
  await expect(page.getByText("Durata mediana")).toBeVisible();
});

test("l'amministratore gestisce gli account e non apre i fascicoli (RF-AUT-03, RF-AUT-04)", async ({ page }) => {
  const nome = `medico.${Date.now()}`;
  await accedi(page, "amministratore");
  await page.goto("/pazienti");
  await expect(page.getByRole("heading", { name: "Account", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Nuovo account" }).click();
  await page.getByLabel("Nome utente").fill(nome);
  await page.getByLabel("Password iniziale").fill("password-di-prova");
  await page.getByLabel("Ruolo").selectOption("MEDICO");
  await page.getByRole("button", { name: "Crea account" }).click();
  await expect(page.getByText(`Account ${nome} creato.`)).toBeVisible();
  await page.getByRole("row", { name: new RegExp(nome) }).getByRole("button", { name: "Disattiva" }).click();
  await expect(page.getByText("non può più accedere")).toBeVisible();
});

test("il traffico non cifrato è rimandato su HTTPS e l'avviso è su ogni pagina (RNF-SEC-02, RNF-SAF-03)", async ({ page, request }) => {
  for (const percorso of ["/", "/api/pazienti"]) {
    const risposta = await request.get(`http://localhost:8080${percorso}`, { maxRedirects: 0 });
    expect(risposta.status()).toBe(301);
    expect(risposta.headers()["location"]).toBe(`https://localhost:8443${percorso}`);
  }
  const pagine = { "medico.reparto": ["/pazienti"], "responsabile.laboratorio": ["/regole", "/registro"], amministratore: ["/account", "/anagrafica"] };
  for (const [utente, indirizzi] of Object.entries(pagine)) {
    await accedi(page, utente);
    for (const indirizzo of indirizzi) {
      await page.goto(indirizzo);
      await expect(page.locator("h1")).toBeVisible();
      await expect(page.getByText("non destinato all'uso clinico")).toBeVisible();
    }
    await page.getByRole("button", { name: "Esci" }).click();
  }
});

test("medico e amministratore aggiungono un paziente (RF-PAZ-01)", async ({ page }) => {
  const compila = async (cognome: string) => {
    await page.getByRole("button", { name: "Nuovo paziente" }).click();
    await page.getByLabel("Cognome").fill(cognome);
    await page.getByLabel("Nome", { exact: true }).fill("Sara");
    await page.getByLabel("Data di nascita").fill("1980-01-31");
    await page.getByRole("button", { name: "Genera un codice di prova" }).click();
    const codice = await page.getByLabel("Codice fiscale").inputValue();
    await page.getByRole("button", { name: "Aggiungi il paziente" }).click();
    return codice;
  };
  await accedi(page, "medico.reparto");
  const codice = await compila("Blu");
  // Si apre il fascicolo vuoto, pronto per l'import.
  await expect(page.getByRole("heading", { name: "Blu Sara" })).toBeVisible();
  const referto = `Paziente;Sara Blu\nCodice fiscale;${codice}\nData prelievo;20/12/2026\nLaboratorio;Laboratorio Alfa\n\n`
    + "Esame;Risultato;Unità;Intervallo di riferimento;Indicatore\nPotassio;6,9;mmol/L;3,5 - 5,0;H\n";
  await page.locator("input[type=file]").setInputFiles({ name: "lab.csv", mimeType: "text/csv", buffer: Buffer.from(referto) });
  await expect(page.getByText("Da verificare: sintesi non verificata")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Sintesi", exact: true }).click();
  await expect(page.getByText("Critico: potassio 6,9 mmol/L")).toBeVisible();
  await page.getByRole("button", { name: "Esci" }).click();

  await accedi(page, "amministratore");
  await page.getByRole("link", { name: "Pazienti" }).click();
  await compila("Viola");
  await expect(page.getByText("Viola Sara è in elenco")).toBeVisible();
  await expect(page.getByRole("link", { name: "Viola Sara" })).toHaveCount(0);   // nessun accesso al fascicolo
  await page.getByRole("button", { name: "Esci" }).click();

  await accedi(page, "responsabile.laboratorio");
  await page.goto("/pazienti");
  await expect(page.getByRole("button", { name: "Nuovo paziente" })).toHaveCount(0);
});

test("un referto caricato per errore si toglie e si ripristina (RF-IMP-06)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Verdi Anna" }).click();
  await page.locator("input[type=file]").setInputFiles(cartella("paziente-02").slice(0, 2));
  await expect(page.getByText("sintesi non verificata")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Togli 02_rx" }).click();
  await page.getByLabel("È di un altro paziente").check();
  await page.getByRole("button", { name: "Togli il referto" }).click();
  await expect(page.getByText("tolto dal fascicolo")).toBeVisible();
  await expect(page.getByText("1 referto", { exact: true })).toBeVisible();
  await page.getByText("Referti tolti").click();
  await expect(page.getByText("Motivo: È di un altro paziente")).toBeVisible();
  await page.getByRole("button", { name: "Ripristina 02_rx" }).click();
  await expect(page.getByText("è di nuovo nel fascicolo")).toBeVisible();
  await expect(page.getByText("2 referti", { exact: true })).toBeVisible();
});

test("un dubbio sull'identità si risolve durante la revisione (RF-IMP-07)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Gialli Paola" }).click();
  const referto = (nome: string, potassio: string) => ({
    name: `${nome}.csv`, mimeType: "text/csv",
    buffer: Buffer.from(`Paziente;Marta Neri\nCodice fiscale;GLLPLA80A70X000Y\nData prelievo;0${potassio[0]}/12/2026\nLaboratorio;Laboratorio Alfa\n\n`
      + `Esame;Risultato;Unità;Intervallo di riferimento;Indicatore\nPotassio;${potassio};mmol/L;3,5 - 5,0;\n`),
  });
  await page.locator("input[type=file]").setInputFiles([referto("uno", "4,1"), referto("due", "5,0")]);
  await expect(page.getByText("sintesi non verificata")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Inizia la revisione" }).click();
  await expect(page.getByText("Domanda 1 di 2")).toBeVisible();
  await expect(page.getByText("Il nome nel referto non corrisponde")).toBeVisible();
  await expect(page.getByText("Marta Neri")).toBeVisible();   // chi compare nel file, accanto alla domanda
  await page.getByRole("button", { name: /^Sì, va tenuto/ }).click();
  await expect(page.getByText("Domanda 2 di 2")).toBeVisible();
  await page.reload();   // ricaricando la pagina si resta sulla stessa domanda
  await expect(page.getByText("Domanda 2 di 2")).toBeVisible();
  await page.getByRole("button", { name: /^No, lo tolgo/ }).click();
  await page.getByRole("button", { name: "Togli il referto" }).click();
  await expect(page.getByText("1 referto", { exact: true })).toBeVisible();
  await expect(page.getByText("sintesi non verificata")).toBeVisible({ timeout: 30_000 });
  // La sintesi è nuova e la domanda si ripete, ma si vede la risposta di prima (RF-REV-10).
  await page.getByRole("button", { name: "Inizia la revisione" }).click();
  await expect(page.getByText(/L'ultima volta.*medico.reparto aveva risposto: confermato/)).toBeVisible();
});

test("la data che manca nel referto si scrive a mano (RF-IMP-08)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Gialli Paola" }).click();
  await page.getByRole("button", { name: /^Referti/ }).click();
  await page.locator("input[type=file]").setInputFiles({
    name: "senza-data.csv", mimeType: "text/csv",
    buffer: Buffer.from("Paziente;Paola Gialli\nCodice fiscale;GLLPLA80A70X000Y\nLaboratorio;Laboratorio Alfa\n\n"
      + "Esame;Risultato;Unità;Intervallo di riferimento;Indicatore\nSodio;141;mmol/L;136 - 145;\n"),
  });
  await expect(page.getByText("manca la data dell'esame")).toBeVisible({ timeout: 30_000 });
  await page.getByRole("button", { name: "Scrivi la data di senza-data.csv" }).click();
  await page.getByLabel("Data dell'esame").fill("2026-12-03");
  await page.getByRole("button", { name: "Salva e leggi il referto" }).click();
  await expect(page.getByText("viene letto di nuovo")).toBeVisible();
  await expect(page.getByText("03/12/2026")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("manca la data dell'esame")).toBeHidden();
});

test("un paziente si modifica, si elimina e si ripristina (RF-PAZ-02, RF-PAZ-03)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Gialli Paola" }).click();
  await page.getByRole("button", { name: "Modifica dati" }).click();
  await page.getByLabel("Nome", { exact: true }).fill("Paola Maria");
  await page.getByRole("button", { name: "Salva le modifiche" }).click();
  await expect(page.getByRole("heading", { name: "Gialli Paola Maria" })).toBeVisible();
  await page.getByRole("button", { name: "Elimina", exact: true }).click();
  await page.getByLabel("È un doppione").check();
  await page.getByRole("button", { name: "Elimina il paziente" }).click();
  await expect(page.getByText("Gialli Paola Maria eliminato")).toBeVisible();
  await expect(page.getByRole("link", { name: "Gialli Paola Maria" })).toBeHidden();
  await page.getByRole("button", { name: "Esci" }).click();
  await accedi(page, "amministratore");
  await page.getByRole("link", { name: "Pazienti" }).click();
  await page.getByText("Pazienti eliminati").click();
  await expect(page.getByText("Motivo: È un doppione")).toBeVisible();
  await page.getByRole("button", { name: "Ripristina Gialli Paola Maria" }).click();
  await expect(page.getByText("è di nuovo in elenco")).toBeVisible();
  await page.getByRole("button", { name: "Modifica Gialli Paola Maria" }).click();
  await page.getByLabel("Codice fiscale").fill("RSSMRA58E14X000T");
  await page.getByRole("button", { name: "Salva le modifiche" }).click();
  await expect(page.getByText("non corrisponde alla data di nascita")).toBeVisible();   // resta aperto e spiega perché
});

test("una regola si approva dopo averne visto l'effetto (RF-GRA-09, RF-GRA-07)", async ({ page }) => {
  await accedi(page, "responsabile.laboratorio");
  await page.getByRole("button", { name: "Nuova versione di LAB-NA-01" }).click();
  await page.getByLabel("Critico se minore di").fill("12");
  await page.getByRole("button", { name: "Proponi", exact: true }).click();
  await expect(page.getByText(/12 non è plausibile per Sodio.*virgola/)).toBeVisible();
  await page.getByLabel("Critico se minore di").fill("125");
  await page.getByRole("button", { name: "Proponi", exact: true }).click();
  await page.getByRole("button", { name: "Approva", exact: true }).click();
  await expect(page.getByText(/Effetto sui valori di sodio in archivio/)).toBeVisible();
  await page.getByRole("button", { name: "Approva la regola" }).click();
  await expect(page.getByRole("row", { name: /LAB-NA-01 v1.1.*in vigore/ })).toBeVisible();
});

test("la password si cambia e si reimposta (RF-AUT-05)", async ({ page }) => {
  const nome = `prova.${Date.now()}`, prima = "tre civette 1", poi = "quattro gufi 2";
  await accedi(page, "amministratore");
  await page.getByRole("button", { name: "Nuovo account" }).click();
  await page.getByLabel("Nome utente").fill(nome);
  await page.getByLabel("Password iniziale").fill(prima);
  await page.getByLabel("Ruolo").selectOption("MEDICO");
  await page.getByRole("button", { name: "Crea account" }).click();
  await expect(page.getByText(`Account ${nome} creato.`)).toBeVisible();
  await page.getByRole("button", { name: "Esci" }).click();
  await accedi(page, nome, prima);
  await page.getByRole("button", { name: /cambia password/ }).click();
  await page.getByLabel("Password attuale").fill(prima);
  await page.getByLabel("Password nuova", { exact: true }).fill(poi);
  await page.getByLabel("Ripeti la password nuova").fill(poi);
  await page.getByRole("button", { name: "Cambia password", exact: true }).click();
  await expect(page.getByText("Password cambiata.")).toBeVisible();
  await page.getByRole("button", { name: "Chiudi" }).click();
  await page.getByRole("button", { name: "Esci" }).click();
  await accedi(page, nome, poi);
});

test("la sintesi si stampa con il paziente e lo stato (RF-SIN-09)", async ({ page }) => {
  await accedi(page, "medico.reparto");
  await page.getByRole("link", { name: "Rossi Mario" }).click();
  await expect(page.getByRole("button", { name: "Stampa" })).toBeVisible();
  await page.emulateMedia({ media: "print" });
  await expect(page.getByRole("heading", { name: "Sintesi dei referti di Rossi Mario" })).toBeVisible();
  await expect(page.getByText(/^Verificata da medico.reparto il/).last()).toBeVisible();
  await expect(page.getByRole("button", { name: "Esci", exact: true })).toBeHidden();
});

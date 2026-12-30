/* Misura i tempi richiesti da RNF-PRE-01 e RNF-PRE-02 sul computer su cui viene eseguito.
 *
 * Uso, dalla cartella frontend e con Docker Desktop acceso:   npm run tempi
 *
 * Avvia una copia separata del sistema (progetto Docker «refertia-misure», porta 9443), quindi non tocca
 * i dati della copia normale. Per 5 volte parte da un database vuoto, importa il set da 20 referti e aspetta
 * la sintesi Da verificare; poi ripete 20 volte ogni operazione dell'interfaccia. I tempi vanno dal clic a
 * quando il risultato è visibile nella pagina. Salva tutto in docs/misure. */
import { chromium } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { cpus, platform, release, totalmem } from "node:os";
import { join } from "node:path";

const RADICE = join(import.meta.dirname, "..", "..");
const ELABORAZIONI = Number(process.env.ELABORAZIONI ?? 5);
const RIPETIZIONI = Number(process.env.RIPETIZIONI ?? 20);
const LIMITI = { elaborazione: 120_000, operazione: 1_000 };
const REFERTI = join(RADICE, "dati-test", "referti", "paziente-05");
const file = readdirSync(REFERTI).sort().map((f) => join(REFERTI, f));
const composeExtra = process.env.COMPOSE_EXTRA?.split(" ") ?? [];

const ambiente = { ...process.env, PORTA_HTTPS: "9443", PORTA_HTTP: "9080" };
const compose = (argomenti, opzioni = {}) =>
  execFileSync("docker", ["compose", "-p", "refertia-misure", ...composeExtra, ...argomenti], { cwd: RADICE, env: ambiente, encoding: "utf-8", stdio: ["ignore", "pipe", "inherit"], ...opzioni });

const env = readFileSync(join(RADICE, ".env"), "utf-8");
const password = env.match(/^PASSWORD_DEMO=(.*)$/m)?.[1].trim() || "refertia-demo";

async function apriBrowser() {
  const tentativi = process.env.CHROME_PATH ? [{ executablePath: process.env.CHROME_PATH }] : [{ channel: "chrome" }, { channel: "msedge" }, {}];
  for (const t of tentativi) {
    try { return await chromium.launch(t); } catch { /* si prova il browser successivo */ }
  }
  throw new Error("Nessun browser trovato: installare Chrome, oppure eseguire «npx playwright install chromium».");
}

async function accedi(browser) {
  const contesto = await browser.newContext({ baseURL: "https://localhost:9443", ignoreHTTPSErrors: true, locale: "it-IT", viewport: { width: 1440, height: 900 } });
  const pagina = await contesto.newPage();
  await pagina.goto("/");
  await pagina.getByLabel("Nome utente").fill("medico.reparto");
  await pagina.getByLabel("Password").fill(password);
  await pagina.getByRole("button", { name: "Accedi" }).click();
  await pagina.getByRole("link", { name: "Neri" }).waitFor();
  return pagina;
}

/** Millisecondi tra l'azione e la comparsa dell'elemento atteso. */
async function cronometra(azione, atteso, timeout = 30_000) {
  const inizio = performance.now();
  await azione();
  await atteso.waitFor({ timeout });
  return Math.round(performance.now() - inizio);
}

function csv(numero) {
  const righe = ["Laboratorio;Laboratorio Alfa", "Paziente;" + paziente.nome + " " + paziente.cognome, `Codice fiscale;${paziente.codice_fiscale}`,
    "Data prelievo;01/12/2026", `Nota;misura dei tempi ${numero}`, "", "Esame;Risultato;Unità;Intervallo di riferimento;Indicatore", "Sodio;139;mmol/L;136 - 145;"];
  return { name: `misura-${numero}.csv`, mimeType: "text/csv", buffer: Buffer.from(righe.join("\n"), "utf-8") };
}
const paziente = JSON.parse(readFileSync(join(RADICE, "dati-test", "pazienti.json"), "utf-8")).find((p) => p.id === "paziente-05");

const elaborazioni = [];
const operazioni = { "vista del paziente": [], "referto con la fonte evidenziata": [], "coda di revisione": [], "registrazione di una decisione": [], "risposta alla richiesta di import": [] };
let adattatore = "";
const browser = await apriBrowser();
try {
  compose(["down", "-v"]);
  for (let i = 1; i <= ELABORAZIONI; i++) {
    compose(["up", "-d", "--wait", ...(i === 1 && !composeExtra.length ? ["--build"] : [])]);
    adattatore = compose(["exec", "-T", "backend", "printenv", "IA_ADATTATORE"]).trim();
    const p = await accedi(browser);
    await p.getByRole("link", { name: "Neri" }).click();
    await p.getByRole("button", { name: /^Referti/ }).click();
    elaborazioni.push(await cronometra(() => p.locator("input[type=file]").setInputFiles(file), p.getByText("Da verificare: sintesi non verificata"), 600_000));
    const errori = await p.locator(".elenco-referti li", { hasText: /errore|non interpretato/i }).count();
    console.log(`Elaborazione ${i} di ${ELABORAZIONI}: ${(elaborazioni.at(-1) / 1000).toFixed(1)} s, referti in errore ${errori}`);
    if (errori) console.log("  ATTENZIONE: con referti in errore la misura non è valida.");
    if (i < ELABORAZIONI) { await p.context().close(); compose(["down", "-v"]); continue; }

    for (let n = 0; n < RIPETIZIONI; n++) {
      await p.goto("/");
      operazioni["vista del paziente"].push(await cronometra(() => p.getByRole("link", { name: "Neri" }).click(), p.locator(".sezione .riga-testo").first()));
      const riga = p.locator(".sezione .riga-testo").nth(n);
      operazioni["referto con la fonte evidenziata"].push(await cronometra(() => riga.click(), p.locator(".colonna-fonte .evidenziata").first()));
      operazioni["coda di revisione"].push(await cronometra(
        () => p.getByRole("button", { name: /(la revisione|alla conferma)$/ }).click(), p.locator(".confronto mark, .confronto .evidenziata").first()));
      await p.waitForTimeout(500);   // le risposte si attivano dopo 0,4 s, contro i doppi clic
      const risposta = p.waitForResponse((r) => r.request().method() === "PATCH");
      const inizio = performance.now();
      await p.getByRole("button", { name: /^(Sì, confermo|No, va bene così|Presente|Assente|Certo|Possibile|Probabile|Sì, l'ho letto)/ }).first().click();
      await risposta;
      await p.getByText(`${n + 1} decisi su`).waitFor();
      operazioni["registrazione di una decisione"].push(Math.round(performance.now() - inizio));
    }
    await p.goto("/");
    await p.getByRole("link", { name: "Neri" }).click();
    await p.getByRole("button", { name: /^Referti/ }).click();
    for (let n = 0; n < RIPETIZIONI; n++) {
      const risposta = p.waitForResponse((r) => r.request().method() === "POST" && r.url().endsWith("/referti"));
      const inizio = performance.now();
      await p.locator("input[type=file]").setInputFiles(csv(n));
      const esito = await risposta;
      operazioni["risposta alla richiesta di import"].push(Math.round(performance.now() - inizio));
      if (esito.status() !== 202) throw new Error(`import rifiutato: ${await esito.text()}`);
      await p.waitForTimeout(1500);
    }
  }
} finally {
  await browser.close();
  compose(["down", "-v"]);
}

const mediana = (v) => { const o = [...v].sort((a, b) => a - b); return (o[(o.length - 1) >> 1] + o[o.length >> 1]) / 2; };
const righe = [["elaborazione di 20 referti", elaborazioni, LIMITI.elaborazione], ...Object.entries(operazioni).map(([n, v]) => [n, v, LIMITI.operazione])]
  .map(([nome, v, limite]) => ({ operazione: nome, misure: v.length, mediana_ms: mediana(v), massimo_ms: Math.max(...v), limite_ms: limite, esito: Math.max(...v) <= limite ? "superato" : "NON superato" }));
console.table(righe);
if (adattatore === "registrato") console.log("Adattatore «registrato»: le risposte sono già pronte, quindi l'elaborazione non vale per RNF-PRE-01.");

const risultato = {
  data: new Date().toISOString(), adattatore,
  computer: { processore: cpus()[0]?.model.trim(), core_logici: cpus().length, ram_gb: Math.round(totalmem() / 2 ** 30), sistema: `${platform()} ${release()}` },
  riepilogo: righe, elaborazioni_ms: elaborazioni, operazioni_ms: operazioni,
};
const cartella = join(RADICE, "docs", "misure");
mkdirSync(cartella, { recursive: true });
const destinazione = join(cartella, `tempi-${risultato.data.slice(0, 16).replace(/[:T]/g, "-")}-${adattatore}.json`);
writeFileSync(destinazione, JSON.stringify(risultato, null, 1) + "\n");
console.log(`Computer: ${risultato.computer.processore}, ${risultato.computer.ram_gb} GB\nSalvato in ${destinazione}`);

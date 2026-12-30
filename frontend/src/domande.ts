// Trasforma un elemento della coda in una domanda semplice per il medico.
import { data, intervallo, minuscolo, nomeConfronto, risultato } from "./formato";
import type { DatiReperto } from "./componenti/ModuliDato";
import type { Decisione, Elemento, Reperto } from "./tipi";

const maiuscola = (testo: string) => testo.charAt(0).toUpperCase() + testo.slice(1);

/** Che cosa scriverà la sintesi, in parole. */
export function lettura(e: Elemento): string {
  const d = e.dato;
  if (d?.tipo === "VALORE") return `${d.parametro} ${risultato(d)}`;
  if (d) return maiuscola(d.entita);
  if (e.frase) return e.frase.copertura === "PARZIALE" ? "Manca qualcosa" : "Nessun dato";
  return dubbioSulReferto(e) ? "Referto da controllare" : e.referto.stato === "COMPLETATA" ? "Referto letto in parte" : "Referto non letto";
}

/** Un referto letto ma con un dubbio: può essere un doppione o di un'altra persona (RF-IMP-07). */
export function dubbioSulReferto(e: Elemento): boolean {
  return !e.dato && !e.frase && e.referto.stato === "COMPLETATA" && e.motivo.split("; ").some((m) => !/^lett[oi] \d/.test(m));
}

export function domanda(e: Elemento): string {
  if (e.frase) return "Va aggiunto qualcosa alla sintesi?";
  if (!e.dato) return dubbioSulReferto(e) ? "Il referto va tenuto nel fascicolo?" : "Hai letto l'originale?";
  if (e.dato.tipo === "REPERTO" && diversi(e.dato).length) return "Quale delle due è giusta?";
  return e.dato.tipo === "VALORE" ? "Il valore è riportato bene?" : "È giusto?";
}

/** Perché l'elemento è in coda, una frase per ogni motivo. */
export function perche(e: Elemento): string[] {
  const d = e.dato;
  if (e.frase) {
    const manca = e.frase.dettaglio_copertura?.replace("non estratto: ", "");
    return [manca ? `Da questa frase non è stato ricavato: ${manca}.` : "Da questa frase non è stato ricavato nulla."];
  }
  if (!d) return e.motivo.split("; ").map((m) => `${maiuscola(m)}.`);
  const motivi: string[] = [];
  if (d.tipo === "VALORE") {
    for (const r of d.regole) if (r.livello === "CRITICO") motivi.push(`Il valore è critico secondo la regola ${r.codice}.`);
  }
  for (const v of d.verifiche) {
    if (v.esito === "DISCORDANZA") motivi.push("L'IA e il controllo automatico hanno letto la frase in modo diverso.");
    else if (v.esito === "FALLITA") motivi.push(`Un controllo non torna: ${v.dettaglio}.`);
  }
  if (d.tipo === "REPERTO") {
    if (d.confronto === "NUOVO") motivi.push("È una novità rispetto agli esami precedenti.");
    if (d.confronto === "AUMENTATO") motivi.push("È aumentato rispetto a prima.");
    if (d.certezza !== "CERTO") motivi.push("Il referto lo dà come non sicuro.");
    if (d.follow_up) motivi.push("Il referto consiglia un controllo.");
  }
  return motivi.length ? motivi : [`${maiuscola(e.motivo)}.`];
}

/** Dettagli sotto la lettura: sede, confronto, controllo consigliato, intervallo. */
export function dettagli(e: Elemento): string[] {
  const d = e.dato;
  if (!d) return [];
  if (d.tipo === "VALORE") return [`Intervallo di riferimento ${intervallo(d)}`];
  return [
    d.sede && `Sede: ${d.sede}`,
    d.confronto && `Rispetto a prima: ${nomeConfronto(d.confronto)}${d.data_confronto ? ` (esame del ${data(d.data_confronto)})` : ""}`,
    d.follow_up && `Controllo consigliato: ${d.follow_up}`,
  ].filter((x): x is string => Boolean(x));
}

type Attributo = "polarita" | "certezza" | "confronto";

/** Attributi su cui l'IA e l'analizzatore a regole non concordano (RF-VER-05). */
export function diversi(r: Reperto): Attributo[] {
  const a = r.analizzatore;
  if (!a || !r.verifiche.some((v) => v.esito === "DISCORDANZA")) return [];
  return (["polarita", "certezza", "confronto"] as const).filter((k) => r[k] !== a[k]);
}

export function descrivi(valori: Pick<Reperto, Attributo>, quali: Attributo[]): string {
  return maiuscola(quali.map((k) => (k === "confronto" ? (valori.confronto ? minuscolo(valori.confronto) : "nessun confronto") : minuscolo(valori[k]))).join(", "));
}

/** Il reperto con gli attributi letti dall'analizzatore: è la correzione proposta al medico. */
export function secondoIlControllo(r: Reperto): DatiReperto {
  const a = r.analizzatore!;
  return {
    entita: r.entita, sede: r.sede, polarita: a.polarita, certezza: a.certezza, confronto: a.confronto,
    data_confronto: a.confronto ? r.data_confronto : null, follow_up: r.follow_up,
  };
}

export interface Risposta { decisione: Decisione; nome: string; spiegazione: string }

export function risposte(e: Elemento): Risposta[] {
  if (e.frase) {
    return [
      { decisione: "CORREGGO", nome: "Sì, aggiungo", spiegazione: "Scrivo il reperto che manca" },
      { decisione: "CONFERMO", nome: "No, va bene così", spiegazione: "Ho letto la frase" },
      { decisione: "NON_PERTINENTE", nome: "Non serve", spiegazione: "Non riguarda la sintesi" },
    ];
  }
  if (!e.dato) {
    // Un valore si aggiunge solo a un referto di laboratorio letto in parte.
    const parziale = e.referto.tipo === "LABORATORIO" && e.referto.stato === "COMPLETATA" && /(^|; )lett[oi] \d/.test(e.motivo);
    if (dubbioSulReferto(e)) {
      return [
        { decisione: "CONFERMO", nome: "Sì, va tenuto", spiegazione: "È di questo paziente e serve" },
        ...(parziale ? [{ decisione: "CORREGGO" as const, nome: "Aggiungo un valore", spiegazione: "Scrivo la riga che manca" }] : []),
      ];
    }
    return [
      { decisione: "CONFERMO", nome: "Sì, l'ho letto", spiegazione: "Ne terrò conto io" },
      ...(parziale ? [{ decisione: "CORREGGO" as const, nome: "Aggiungo un valore", spiegazione: "Scrivo la riga che manca" }] : []),
      { decisione: "NON_PERTINENTE", nome: "Non serve", spiegazione: "Non riguarda la sintesi" },
    ];
  }
  return [
    { decisione: "CONFERMO", nome: "Sì, confermo", spiegazione: "Resta nella sintesi" },
    { decisione: "CORREGGO", nome: "No, correggo", spiegazione: "Scrivo il dato giusto" },
    { decisione: "NON_PERTINENTE", nome: "Non serve", spiegazione: "Lo tolgo dalla sintesi" },
  ];
}

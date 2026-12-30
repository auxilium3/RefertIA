// Testi e formati in italiano per i valori che arrivano dall'API.
import type { Confronto, Copertura, Dato, Elemento, Paziente, Ruolo, Sezione, StatoReferto, StatoSintesi, Valore } from "./tipi";

export const NOMI_RUOLO: Record<Ruolo, string> = {
  MEDICO: "Medico di reparto", RESPONSABILE_CLINICO: "Responsabile clinico", AMMINISTRATORE: "Amministratore",
};
export const NOMI_STATO_REFERTO: Record<StatoReferto, string> = {
  IN_CORSO: "In corso", COMPLETATA: "Completata", ERRORE: "Errore", NON_INTERPRETATO: "Non interpretato", ALTERATO: "Alterato",
};
export const NOMI_STATO_SINTESI: Record<StatoSintesi, string> = {
  IN_ELABORAZIONE: "In elaborazione", DA_VERIFICARE: "Da verificare", IN_VERIFICA: "In verifica", VERIFICATA: "Verificata",
  SCARTATA: "Scartata", OBSOLETA: "Obsoleta", ERRORE_ELABORAZIONE: "Errore di elaborazione",
};
export const NOMI_SEZIONE: Record<Sezione, string> = {
  VALORI_CRITICI: "Valori critici", VALORI_FUORI_INTERVALLO: "Valori fuori intervallo", REPERTI_PRESENTI: "Reperti presenti",
  REPERTI_ESCLUSI: "Reperti esclusi", REPERTI_INCERTI: "Reperti incerti", CONFRONTI: "Confronti con esami precedenti",
  FOLLOW_UP: "Follow-up raccomandati",
};
/** Nomi corti per l'indice della sintesi. */
export const INDICE_SEZIONI: Record<Sezione, string> = {
  VALORI_CRITICI: "Critici", VALORI_FUORI_INTERVALLO: "Fuori intervallo", REPERTI_PRESENTI: "Presenti", REPERTI_ESCLUSI: "Esclusi",
  REPERTI_INCERTI: "Incerti", CONFRONTI: "Confronti", FOLLOW_UP: "Follow-up",
};
export const NOMI_COPERTURA: Record<Copertura, string> = {
  COPERTA: "coperte", PARZIALE: "parziali", NON_CLINICA: "non cliniche", NON_COPERTA: "non coperte",
};
export const NOMI_CLASSE: Record<number, string> = {
  1: "Valori critici", 2: "Controlli falliti e discordanze", 3: "Conclusioni non coperte", 4: "Novità e peggioramenti",
  5: "Reperti incerti", 6: "Follow-up", 7: "Altre frasi non coperte",
};
export const NOMI_ORIGINE = { PARSER: "Parser", SERVIZIO_IA: "Servizio IA", MEDICO: "Medico" } as const;
export const NOMI_VERIFICA: Record<string, string> = {
  V1: "V1 Esistenza", V2: "V2 Attribuzione", V3: "V3 Interpretazione", L1: "L1 Coerenza di riga", L2: "L2 Dizionario",
  L3: "L3 Plausibilità", L4: "L4 Intervallo atteso", L5: "L5 Indicatore",
};

export const minuscolo = (testo: string) => testo.toLowerCase();
export const nomeConfronto = (c: Confronto | null) => (c ? minuscolo(c) : "nessuno");

export function data(iso: string | null | undefined): string {
  if (!iso) return "data non indicata";
  const [a, m, g] = iso.slice(0, 10).split("-");
  return `${g}/${m}/${a}`;
}

/** «68 anni»; per i bambini piccoli i mesi. */
export function eta(nascita: string, oggi = new Date()): string {
  const [a, m, g] = nascita.split("-").map(Number) as [number, number, number];
  const mesi = (oggi.getFullYear() - a) * 12 + (oggi.getMonth() + 1 - m) - (oggi.getDate() < g ? 1 : 0);
  if (mesi < 24) return mesi === 1 ? "1 mese" : `${Math.max(0, mesi)} mesi`;
  return `${Math.floor(mesi / 12)} anni`;
}

export const iniziali = (p: Paziente) => (p.cognome[0]! + p.nome[0]!).toUpperCase();

/** Ricerca per nome, cognome (in qualsiasi ordine) o codice fiscale. */
export function corrisponde(p: Paziente, filtro: string): boolean {
  const testo = `${p.cognome} ${p.nome} ${p.codice_fiscale}`.toLowerCase();
  return filtro.toLowerCase().split(/\s+/).every((parola) => testo.includes(parola));
}

export function dataOra(iso: string | null | undefined): string {
  if (!iso) return "";
  // Gli istanti del server hanno il fuso; la data di firma è già in ora locale.
  const conFuso = /(Z|[+-]\d\d:\d\d)$/.test(iso);
  // Se il referto riporta solo il giorno della firma, l'ora è 00:00 e non si mostra.
  if (!conFuso) return [data(iso), iso.slice(11, 16)].filter((x) => x !== "00:00").join(" ");
  return new Date(iso).toLocaleString("it-IT", {
    timeZone: "Europe/Rome", day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  }).replace(",", "");
}

export const numero = (valore: string | null) => (valore === null ? "" : valore.replace(".", ","));

/** Accetta «4,8» e «4.8»; restituisce il formato dell'API oppure null. */
export function leggiNumero(testo: string): string | null {
  const pulito = testo.trim().replace(",", ".");
  return /^\d+(\.\d+)?$/.test(pulito) ? pulito : null;
}

export function risultato(v: Valore): string {
  const unita = v.unita === v.parametro ? "" : ` ${v.unita}`;
  return `${v.operatore ? `${v.operatore} ` : ""}${numero(v.valore)}${unita}`;
}

export function intervallo(v: { range_min: string | null; range_max: string | null }): string {
  if (v.range_min && v.range_max) return `${numero(v.range_min)}-${numero(v.range_max)}`;
  if (v.range_max) return `< ${numero(v.range_max)}`;
  return v.range_min ? `> ${numero(v.range_min)}` : "non indicato";
}

export function nomeDato(d: Dato): string {
  return d.tipo === "VALORE" ? `${d.parametro} ${risultato(d)}` : d.entita;
}

export function titoloElemento(e: Elemento): string {
  if (e.dato) return nomeDato(e.dato);
  if (e.frase) return e.frase.testo;
  return e.referto.esame ?? e.referto.nome_file;
}

export const percento = (quota: number | null) =>
  quota === null ? "nessun dato" : quota.toLocaleString("it-IT", { style: "percent", maximumFractionDigits: 0 });

/** Stato della sintesi, con l'avviso «non verificata» finché il medico non conferma (RF-SIN-04). */
export function avvisoSintesi(stato: StatoSintesi): string {
  const nome = NOMI_STATO_SINTESI[stato];
  return stato === "DA_VERIFICARE" || stato === "IN_VERIFICA" ? `${nome}: sintesi non verificata` : nome;
}

// Gli identificativi interni servono solo a chi controlla il database: nel registro restano nel suggerimento del mouse.
export const senzaIdentificativi = (oggetto: string) =>
  oggetto.replace(/^elemento [0-9a-f-]{36}: /, "").replace(/ [0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}/g, "");

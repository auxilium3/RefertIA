// Dati restituiti dall'API (backend/app/api/viste.py).
export type Ruolo = "MEDICO" | "RESPONSABILE_CLINICO" | "AMMINISTRATORE";
export type StatoReferto = "IN_CORSO" | "COMPLETATA" | "ERRORE" | "NON_INTERPRETATO" | "ALTERATO";
export type StatoSintesi =
  | "IN_ELABORAZIONE" | "DA_VERIFICARE" | "IN_VERIFICA" | "VERIFICATA" | "SCARTATA" | "OBSOLETA" | "ERRORE_ELABORAZIONE";
export type Sezione =
  | "VALORI_CRITICI" | "VALORI_FUORI_INTERVALLO" | "REPERTI_PRESENTI" | "REPERTI_ESCLUSI" | "REPERTI_INCERTI" | "CONFRONTI" | "FOLLOW_UP";
export type Copertura = "COPERTA" | "PARZIALE" | "NON_CLINICA" | "NON_COPERTA";
export type Polarita = "PRESENTE" | "ASSENTE";
export type Certezza = "CERTO" | "PROBABILE" | "POSSIBILE";
export type Confronto = "NUOVO" | "INVARIATO" | "AUMENTATO" | "RIDOTTO" | "RISOLTO";
export type Decisione = "CONFERMO" | "CORREGGO" | "NON_PERTINENTE";
export type Livello = "CRITICO" | "VARIAZIONE_RILEVANTE";

export interface Utente { id: string; username: string; ruolo: Ruolo; attivo: boolean }

export interface Paziente { id: string; nome: string; cognome: string; codice_fiscale: string; data_nascita: string }
export interface PazienteEliminato extends Paziente { eliminato_il: string; motivo: string }
export interface PazienteInElenco extends Paziente { referti: number; stato_sintesi: StatoSintesi | null; critici: number; da_decidere: number }

export interface Referto {
  id: string; nome_file: string; formato: string; tipo: "LABORATORIO" | "IMAGING" | null; esame: string | null;
  data_esame: string | null; autore: string | null; data_firma: string | null; laboratorio: string | null;
  /** Il file non riporta nessuna data: il medico può scriverla (RF-IMP-08). */
  senza_data: boolean;
  stato: StatoReferto; dettaglio_stato: string | null; sha256: string; importato_il: string; escluso_il: string | null; motivo_esclusione: string | null;
}

export interface Frase {
  id: string; numero: number; inizio: number; fine: number; sezione: string | null; testo: string;
  copertura: Copertura; motivo: string | null; dettaglio_copertura: string | null;
}

export interface RefertoAperto extends Referto {
  alterato: boolean; testo: string | null; frasi: Frase[]; conteggio: Partial<Record<Copertura, number>>;
  tabella: { intestazioni: string[]; righe: { riga: number; pagina: number | null; celle: string[] }[] } | null;
  intestazione: { paziente: string | null; codice_fiscale: string | null; data_nascita: string | null } | null;
}

export interface Verifica { tipo: string; esito: "SUPERATA" | "FALLITA" | "DISCORDANZA"; dettaglio: string | null }

interface DatoComune {
  id: string; origine: "PARSER" | "SERVIZIO_IA" | "MEDICO"; stato: "VERIFICATO" | "CON_SEGNALAZIONI" | "SOSTITUITO";
  corregge_id: string | null; da_decidere: boolean; verifiche: Verifica[];
  referto: { id: string; esame: string | null; data_esame: string | null; nome_file: string };
}
export interface Reperto extends DatoComune {
  tipo: "REPERTO"; frase_id: string; frase: number; testo_frase: string; sezione: string | null; citazione: string;
  entita: string; sede: string | null; polarita: Polarita; certezza: Certezza; confronto: Confronto | null;
  data_confronto: string | null; follow_up: string | null; referto_confronto_id: string | null;
  analizzatore: { polarita: Polarita; certezza: Certezza; confronto: Confronto | null; espressione: string } | null;
}
export interface Valore extends DatoComune {
  tipo: "VALORE"; pagina: number | null; riga: number; parametro: string; loinc: string | null; operatore: string | null;
  valore: string; unita: string; range_min: string | null; range_max: string | null; flag_lab: "H" | "L" | null;
  fuori_intervallo: boolean; regole: { codice: string; versione: string; livello: Livello }[];
}
export type Dato = Reperto | Valore;

export interface IntestazioneSintesi {
  id: string; stato: StatoSintesi; creata_il: string; verificata_il: string | null; verificata_da: string | null;
  motivo_scarto: string | null; versioni_regole: string; coda: { totale: number; decisi: number };
}
export interface Riga {
  id: string; sezione: Sezione | null; testo: string; controlli_falliti: string | null; scartata: boolean; dati: Dato[];
  parole_nuove?: string[];   // solo nella versione discorsiva: parole che non vengono dai dati citati
}
export interface Sintesi extends IntestazioneSintesi { righe: Riga[]; discorsiva: Riga[]; modelli: { estrazione: string[]; discorsiva: string | null } }
export interface VistaPaziente extends Paziente { referti: Referto[]; sintesi: IntestazioneSintesi | null }

export interface Elemento {
  id: string; ordine: number; priorita: number; motivo: string; decisione: Decisione | null; deciso_il: string | null;
  deciso_da: string | null; fonte_aperta: boolean; durata_sec: number | null; tipo: "DATO" | "FRASE" | "REFERTO";
  dato: Dato | null; frase: Frase | null; dato_medico: Dato | null; referto: Referto;
  precedente: { decisione: Decisione; deciso_il: string; deciso_da: string } | null;
}
export interface FollowUp extends Reperto { scadenza: string | null; esame_successivo: { id: string; esame: string | null; data_esame: string } | null }
export interface Parametro { loinc: string; nome: string; misure: number; ultimo: Valore; serie: string[] }
export interface Impatto { valori: number; oggi: number; con_la_proposta: number; in_piu: number; in_meno: number }
export interface Coda extends IntestazioneSintesi { paziente: Paziente; elementi: Elemento[] }

export interface Regola {
  id: string; codice: string; versione: string; loinc: string; parametro: string; unita: string | null;
  sotto: string | null; sopra: string | null; variazione: string | null; variazione_relativa: boolean | null;
  entro_giorni: number | null; livello: Livello; fonte: string; stato: "PROPOSTA" | "APPROVATA";
  approvata_il: string | null; approvata_da: string | null; proposta_da: string | null;
}
export interface Voce { id: string; istante: string; utente: string; azione: string; oggetto: string; dettagli: string | null }
export interface Indicatori {
  decisioni: number; quota_senza_fonte: number | null; durata_mediana_sec: number | null; quota_correzioni: number | null;
}

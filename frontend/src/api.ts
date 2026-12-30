// Chiamate all'API REST. Il token resta nella scheda del browser e scade dopo 30 minuti.
const CHIAVE = "refertia.token", SCADENZA = "refertia.scadenza";
let alTermine: () => void = () => {};

export class ErroreApi extends Error {
  constructor(readonly stato: number, messaggio: string, readonly corpo: Record<string, unknown> = {}) {
    super(messaggio);
  }
}

export const token = {
  leggi: () => sessionStorage.getItem(CHIAVE),
  salva: (valore: string, minuti: number) => {
    sessionStorage.setItem(CHIAVE, valore);
    sessionStorage.setItem(SCADENZA, String(Date.now() + minuti * 60_000));   // con l'orologio di questo computer
  },
  cancella: () => { sessionStorage.removeItem(CHIAVE); sessionStorage.removeItem(SCADENZA); },
  /** Secondi che restano prima della scadenza. */
  restano: () => (Number(sessionStorage.getItem(SCADENZA) ?? 0) - Date.now()) / 1000,
};

export function quandoScadeLaSessione(funzione: () => void) {
  alTermine = funzione;
}

async function richiesta(metodo: string, url: string, corpo?: unknown): Promise<Response> {
  const intestazioni: Record<string, string> = {};
  const attuale = token.leggi();
  if (attuale) intestazioni.Authorization = `Bearer ${attuale}`;
  if (corpo !== undefined && !(corpo instanceof FormData)) intestazioni["Content-Type"] = "application/json";
  let risposta: Response;
  try {
    risposta = await fetch(`/api${url}`, {
      method: metodo,
      headers: intestazioni,
      body: corpo instanceof FormData ? corpo : corpo === undefined ? undefined : JSON.stringify(corpo),
    });
  } catch {
    throw new ErroreApi(0, "Il server non risponde. Controllare che RefertIA sia avviata.");
  }
  if (risposta.ok) return risposta;
  const contenuto = await risposta.json().catch(() => ({}));
  if (risposta.status === 401 && attuale) alTermine();
  if (risposta.status === 413) throw new ErroreApi(413, "I file scelti sono troppo grandi: importarne pochi per volta.");
  if (risposta.status === 502 || risposta.status === 504) throw new ErroreApi(risposta.status, "Il server si sta avviando o non risponde: riprovare tra poco.");
  const dettaglio = contenuto.detail;
  const messaggio = typeof dettaglio === "string" ? dettaglio : dettaglio?.messaggio;
  throw new ErroreApi(risposta.status, messaggio ?? `Errore ${risposta.status}`, typeof dettaglio === "object" ? dettaglio : contenuto);
}

async function json<T>(metodo: string, url: string, corpo?: unknown): Promise<T> {
  return (await richiesta(metodo, url, corpo)).json();
}

export const api = {
  get: <T>(url: string) => json<T>("GET", url),
  post: <T>(url: string, corpo?: unknown) => json<T>("POST", url, corpo),
  patch: <T>(url: string, corpo: unknown) => json<T>("PATCH", url, corpo),
  file: async (url: string) => (await richiesta("GET", url)).blob(),
};

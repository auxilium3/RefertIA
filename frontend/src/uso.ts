import { useCallback, useEffect, useState } from "react";
import { api } from "./api";

/** Titolo della scheda del browser: distingue le pagine nella cronologia e per chi usa un lettore di schermo. */
export function useTitolo(titolo: string) {
  useEffect(() => { document.title = `${titolo} | RefertIA`; }, [titolo]);
}

/** Legge una risorsa dell'API; ricarica() la rilegge mantenendo a schermo i dati precedenti. */
export function useRisorsa<T>(url: string | null) {
  const [dati, setDati] = useState<T | null>(null);
  const [errore, setErrore] = useState<string | null>(null);

  const ricarica = useCallback(async () => {
    if (!url) return;
    try {
      setDati(await api.get<T>(url));
      setErrore(null);
    } catch (e) {
      setErrore((e as Error).message);
    }
  }, [url]);

  useEffect(() => {
    let attuale = true;
    setDati(null);
    setErrore(null);
    if (url) {
      api.get<T>(url).then((d) => attuale && setDati(d)).catch((e: Error) => attuale && setErrore(e.message));
    }
    return () => { attuale = false; };
  }, [url]);

  return { dati, errore, ricarica, setDati };
}

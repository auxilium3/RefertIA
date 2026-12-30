import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, quandoScadeLaSessione, token } from "./api";
import type { Utente } from "./tipi";

interface Sessione {
  utente: Utente | null;
  pronta: boolean;
  avviso: string | null;
  accedi: (username: string, password: string) => Promise<void>;
  rinnova: () => Promise<void>;
  cambiaPassword: (attuale: string, nuova: string) => Promise<void>;
  esci: () => void;
}

interface Emesso { token: string; scade_tra_minuti: number }

const Contesto = createContext<Sessione | null>(null);

export function FornitoreSessione({ children }: { children: ReactNode }) {
  const [utente, setUtente] = useState<Utente | null>(null);
  const [pronta, setPronta] = useState(!token.leggi());
  const [avviso, setAvviso] = useState<string | null>(null);

  useEffect(() => {
    quandoScadeLaSessione(() => {
      token.cancella();
      setUtente(null);
      setAvviso("La sessione è scaduta dopo 30 minuti. Accedere di nuovo: le decisioni già prese sono salvate.");
    });
    if (token.leggi()) {
      api.get<Utente>("/auth/me").then(setUtente).catch(() => {}).finally(() => setPronta(true));
    }
  }, []);

  const valore = useMemo<Sessione>(() => ({
    utente, pronta, avviso,
    accedi: async (username, password) => {
      const r = await api.post<Emesso & { utente: Utente }>("/auth/login", { username, password });
      token.salva(r.token, r.scade_tra_minuti);
      setAvviso(null);
      setUtente(r.utente);
    },
    rinnova: async () => {
      const r = await api.post<Emesso>("/auth/rinnovo");
      token.salva(r.token, r.scade_tra_minuti);
    },
    cambiaPassword: async (attuale, nuova) => {
      const r = await api.post<Emesso>("/auth/password", { attuale, nuova });
      token.salva(r.token, r.scade_tra_minuti);
    },
    esci: () => {
      token.cancella();
      setAvviso(null);
      setUtente(null);
    },
  }), [utente, pronta, avviso]);

  return <Contesto value={valore}>{children}</Contesto>;
}

export function useSessione(): Sessione {
  const sessione = useContext(Contesto);
  if (!sessione) throw new Error("useSessione va usato dentro FornitoreSessione");
  return sessione;
}

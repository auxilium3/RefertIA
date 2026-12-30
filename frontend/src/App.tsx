import { useState, type ReactNode } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { CambiaPassword } from "./componenti/CambiaPassword";
import { Icona } from "./componenti/Icona";
import { Riparo } from "./componenti/Riparo";
import { Scadenza } from "./componenti/Scadenza";
import { NOMI_RUOLO } from "./formato";
import { Accesso } from "./pagine/Accesso";
import { Anagrafica } from "./pagine/Anagrafica";
import { Account } from "./pagine/Account";
import { Paziente } from "./pagine/Paziente";
import { Pazienti } from "./pagine/Pazienti";
import { Registro } from "./pagine/Registro";
import { Revisione } from "./pagine/Revisione";
import { Regole } from "./pagine/Regole";
import { useSessione } from "./sessione";
import type { Ruolo } from "./tipi";

// Ogni ruolo vede solo le proprie pagine (RF-AUT-02). Il controllo vero è sul server.
const PAGINE: Record<Ruolo, { percorso: string; nome: string; pagina: ReactNode }[]> = {
  MEDICO: [{ percorso: "/pazienti", nome: "Pazienti", pagina: <Pazienti /> }],
  RESPONSABILE_CLINICO: [
    { percorso: "/regole", nome: "Regole di gravità", pagina: <Regole /> },
    { percorso: "/registro", nome: "Registro e indicatori", pagina: <Registro /> },
  ],
  AMMINISTRATORE: [
    { percorso: "/account", nome: "Account", pagina: <Account /> },
    { percorso: "/anagrafica", nome: "Pazienti", pagina: <Anagrafica /> },
  ],
};

export function App() {
  const { utente, pronta, esci } = useSessione();
  const { pathname } = useLocation();
  const [password, setPassword] = useState(false);
  const avviso = <p className="prototipo">Prototipo didattico con dati sintetici, non destinato all'uso clinico</p>;
  return (
    <>
      {!pronta || !utente ? <header>{avviso}</header> : null}
      {!pronta ? <p className="attesa">Caricamento…</p> : !utente ? <Accesso /> : (
        <>
          <a href="#contenuto" className="salta">Vai al contenuto</a>
          <header className="cima">
          {avviso}
          <div className="testata">
            <NavLink to="/" className="marchio"><img src="/icona.svg" alt="" width="26" height="26" /> RefertIA</NavLink>
            <nav aria-label="Pagine">
              {PAGINE[utente.ruolo].map((p) => <NavLink key={p.percorso} to={p.percorso}>{p.nome}</NavLink>)}
            </nav>
            <button type="button" className="chi" title="Cambia password" onClick={() => setPassword(true)}>
              <span>{utente.username}<small>{NOMI_RUOLO[utente.ruolo]}</small></span><Icona nome="chiave" misura={18} /><span className="nascosto">: cambia password</span>
            </button>
            <button type="button" onClick={esci}>Esci</button>
          </div>
          </header>
          <main id="contenuto" tabIndex={-1}>
            <Riparo key={pathname}><Routes>
              {PAGINE[utente.ruolo].map((p) => <Route key={p.percorso} path={p.percorso} element={p.pagina} />)}
              {utente.ruolo === "MEDICO" && (
                <>
                  <Route path="/pazienti/:id" element={<Paziente />} />
                  <Route path="/pazienti/:id/revisione" element={<Revisione />} />
                </>
              )}
              <Route path="*" element={<Navigate to={PAGINE[utente.ruolo][0]!.percorso} replace />} />
            </Routes></Riparo>
          </main>
          <Scadenza />
          {password && <CambiaPassword onChiudi={() => setPassword(false)} />}
        </>
      )}
    </>
  );
}

// Fascia scura in cima a ogni pagina: titolo, stato e azione principale stanno sempre nello stesso posto.
import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { useTitolo } from "../uso";
import { Icona } from "./Icona";

export function Intestazione({ titolo, sotto, indietro, azioni, larga, children }: {
  titolo: string; sotto?: ReactNode; indietro?: { a: string; testo: string }; azioni?: ReactNode; larga?: boolean; children?: ReactNode;
}) {
  useTitolo(titolo);
  return (
    <div className={`intestazione${larga ? " larga" : ""}`}>
      <div className="intestazione-interno">
        {indietro && <Link to={indietro.a} className="indietro"><Icona nome="indietro" misura={16} />{indietro.testo}</Link>}
        <div className="intestazione-riga">
          <div className="intestazione-titolo"><h1>{titolo}</h1>{sotto && <p>{sotto}</p>}</div>
          {azioni && <div className="intestazione-azioni">{azioni}</div>}
        </div>
        {children}
      </div>
    </div>
  );
}

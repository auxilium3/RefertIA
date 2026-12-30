import { useEffect, useRef, type ReactNode } from "react";
import { Icona } from "./Icona";

/** Finestra sopra la pagina; «laterale» la apre a destra, per leggere un referto intero. */
export function Dialogo({ titolo, laterale, onChiudi, children }: { titolo: string; laterale?: boolean; onChiudi: () => void; children: ReactNode }) {
  const elemento = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    elemento.current?.showModal?.();
  }, []);
  return (
    <dialog ref={elemento} className={laterale ? "laterale" : undefined} onClose={onChiudi} aria-labelledby="titolo-dialogo"
      onClick={(e) => { if (laterale && e.target === elemento.current) onChiudi(); }}>
      <div>
        <div className="testa-dialogo">
          <h2 id="titolo-dialogo">{titolo}</h2>
          {laterale && <button type="button" onClick={onChiudi}><Icona nome="chiudi" misura={18} />Chiudi</button>}
        </div>
        {children}
      </div>
    </dialog>
  );
}

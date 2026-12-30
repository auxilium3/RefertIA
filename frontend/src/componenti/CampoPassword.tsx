// Campo password con il pulsante per vedere che cosa si è scritto.
import { useId, useState } from "react";

export function CampoPassword({ etichetta, valore, onCambia, aiuto, autoComplete, autoFocus, minLength }: {
  etichetta: string; valore: string; onCambia: (v: string) => void; aiuto?: string; autoComplete: string; autoFocus?: boolean; minLength?: number;
}) {
  const id = useId();
  const [visibile, setVisibile] = useState(false);
  return (
    <div className="campo-password">
      <label htmlFor={id}>{etichetta}</label>
      <div>
        <input id={id} required type={visibile ? "text" : "password"} autoComplete={autoComplete} autoCapitalize="none" spellCheck={false} autoFocus={autoFocus}
          minLength={minLength} aria-describedby={aiuto ? `${id}-aiuto` : undefined} value={valore} onChange={(e) => onCambia(e.target.value)} />
        <button type="button" aria-pressed={visibile} onClick={() => setVisibile(!visibile)}>{visibile ? "Nascondi" : "Mostra"}</button>
      </div>
      {aiuto && <p id={`${id}-aiuto`} className="secondario">{aiuto}</p>}
    </div>
  );
}

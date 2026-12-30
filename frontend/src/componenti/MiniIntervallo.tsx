// Dove cade un valore rispetto al suo intervallo di riferimento. Il testo accanto dice la stessa cosa.
import type { Valore } from "../tipi";

const LARGO = 120;

/** Posizione da 0 a 1. L'intervallo occupa il terzo centrale; fuori scala il punto si ferma al bordo. */
export function posizione(v: Pick<Valore, "valore" | "range_min" | "range_max">): number | null {
  if (v.range_min === null && v.range_max === null) return null;
  const minimo = Number(v.range_min ?? 0), massimo = v.range_max === null ? minimo * 2 : Number(v.range_max);
  if (!(massimo > minimo)) return null;
  const terzi = 1 + (Number(v.valore) - minimo) / (massimo - minimo);
  return Math.min(1, Math.max(0, terzi / 3));
}

export function MiniIntervallo({ valore }: { valore: Valore }) {
  const p = posizione(valore);
  if (p === null) return null;
  const tono = valore.regole.some((r) => r.livello === "CRITICO") ? "critico" : valore.fuori_intervallo ? "fuori" : "dentro";
  return (
    <svg className={`mini-intervallo ${tono}`} viewBox={`0 0 ${LARGO} 16`} width={LARGO} height="16" aria-hidden="true">
      <rect x="0" y="6" width={LARGO} height="4" rx="2" className="binario" />
      <rect x={LARGO / 3} y="4" width={LARGO / 3} height="8" rx="2" className="norma" />
      <circle cx={6 + p * (LARGO - 12)} cy="8" r="5" className="segno" />
    </svg>
  );
}

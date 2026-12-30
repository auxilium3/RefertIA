// Andamento nel tempo di un parametro. La tabella sotto il grafico riporta gli stessi valori.
import { useState } from "react";
import { data, intervallo, risultato } from "../formato";
import type { Valore } from "../tipi";

const L = 640, A = 240, M = { alto: 24, destra: 70, basso: 32, sinistra: 48 };

function tacche(min: number, max: number): number[] {
  const passo = (max - min) / 4;
  const base = 10 ** Math.floor(Math.log10(passo));
  const comodo = [1, 2, 2.5, 5, 10].map((k) => k * base).find((k) => k >= passo) ?? passo;
  const prima = Math.ceil(min / comodo) * comodo;
  return Array.from({ length: Math.floor((max - prima) / comodo + 1e-9) + 1 }, (_, i) => Number((prima + i * comodo).toPrecision(6)));
}

export function Grafico({ nome, valori }: { nome: string; valori: Valore[] }) {
  const [attivo, setAttivo] = useState<number | null>(null);
  const unita = valori[valori.length - 1]?.unita;
  const punti = valori.filter((v) => v.unita === unita && v.referto.data_esame);
  if (punti.length < 2) return null;

  const tempi = punti.map((v) => Date.parse(v.referto.data_esame!));
  const numeri = punti.map((v) => Number(v.valore));
  const ultimo = punti[punti.length - 1]!;
  const fascia = [ultimo.range_min, ultimo.range_max].map((x) => (x === null ? null : Number(x)));
  const tutti = [...numeri, ...fascia.filter((x): x is number => x !== null)];
  const margine = (Math.max(...tutti) - Math.min(...tutti)) * 0.12 || 1;
  const min = Math.max(0, Math.min(...tutti) - margine), max = Math.max(...tutti) + margine;
  const t0 = tempi[0]!, t1 = Math.max(tempi[tempi.length - 1]!, t0 + 1);
  const x = (t: number) => M.sinistra + ((t - t0) / (t1 - t0)) * (L - M.sinistra - M.destra);
  const y = (n: number) => A - M.basso - ((n - min) / (max - min)) * (A - M.alto - M.basso);
  const scelto = attivo === null ? null : punti[attivo];
  const alto = y(fascia[1] ?? max), basso = y(fascia[0] ?? min);

  return (
    <figure className="grafico">
      <figcaption>{nome}, {unita}. La fascia verde è l'intervallo di riferimento ({intervallo(ultimo)}).</figcaption>
      <div className="area-grafico">
        <svg viewBox={`0 0 ${L} ${A}`} role="img" aria-label={`Andamento di ${nome}: ${punti.map((v) => `${risultato(v)} il ${data(v.referto.data_esame)}`).join(", ")}`}
          onPointerLeave={() => setAttivo(null)}
          onPointerMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            const px = ((e.clientX - r.left) / r.width) * L;
            setAttivo(tempi.reduce((m, t, i) => (Math.abs(x(t) - px) < Math.abs(x(tempi[m]!) - px) ? i : m), 0));
          }}>
          <rect x={M.sinistra} y={alto} width={L - M.sinistra - M.destra} height={Math.max(0, basso - alto)} className="fascia" />
          {tacche(min, max).map((n) => (
            <g key={n}>
              <line x1={M.sinistra} x2={L - M.destra} y1={y(n)} y2={y(n)} className="griglia" />
              <text x={M.sinistra - 8} y={y(n) + 4} textAnchor="end">{n.toLocaleString("it-IT")}</text>
            </g>
          ))}
          {attivo !== null && <line x1={x(tempi[attivo]!)} x2={x(tempi[attivo]!)} y1={M.alto} y2={A - M.basso} className="mirino" />}
          <polyline points={punti.map((_, i) => `${x(tempi[i]!)},${y(numeri[i]!)}`).join(" ")} className="linea" />
          {punti.map((v, i) => <circle key={v.id} cx={x(tempi[i]!)} cy={y(numeri[i]!)} r={attivo === i ? 6 : 5} className="punto" />)}
          <text x={x(t1) + 10} y={y(numeri[numeri.length - 1]!) + 4} className="diretta">{risultato({ ...ultimo, unita: ultimo.parametro })}</text>
          <text x={x(t0)} y={A - 10}>{data(punti[0]!.referto.data_esame)}</text>
          <text x={x(t1)} y={A - 10} textAnchor="end">{data(ultimo.referto.data_esame)}</text>
        </svg>
        {scelto && (
          <p className="suggerimento" style={{ left: `${(x(tempi[attivo!]!) / L) * 100}%` }}>
            <strong>{risultato(scelto)}</strong> {data(scelto.referto.data_esame)}
          </p>
        )}
      </div>
    </figure>
  );
}

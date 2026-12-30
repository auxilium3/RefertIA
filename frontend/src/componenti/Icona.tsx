// Icone disegnate a tratto. Accanto c'è sempre una parola: per questo sono nascoste ai lettori di schermo.
const TRATTI = {
  cerca: "M11 4a7 7 0 1 0 0 14 7 7 0 0 0 0-14M16.2 16.2 21 21",
  nuovo: "M12 5v14M5 12h14",
  avanti: "M9 5l7 7-7 7",
  indietro: "M15 5l-7 7 7 7",
  spunta: "M4.5 12.5l5 5 10-11",
  matita: "M4 20l1-4L16 5l3 3L8 19zM14 7l3 3",
  togli: "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17M8 12h8",
  carica: "M12 16V4M7 9l5-5 5 5M4 16v4h16v-4",
  copia: "M9 9h11v11H9zM5 15H4V4h11v1",
  attenzione: "M12 4 2.8 20h18.4zM12 10v4.5M12 17.2v.3",
  documento: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6",
  chiudi: "M6 6l12 12M18 6L6 18",
  cestino: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5",
  chiave: "M14.5 3.5a6 6 0 1 0 5.6 8.1 6 6 0 0 0-5.6-8.1M10 13l-7 7v1.5h3V19h2.5v-2.5H11M16 8.2v.1",
  stampa: "M7 8V3h10v5M7 17H4V8h16v9h-3M7 14h10v7H7z",
  calendario: "M4 6h16v15H4zM4 10.5h16M8 3v5M16 3v5",
  ripeti: "M20 11a8 8 0 1 0-2 6.2M20 5v6h-6",
} as const;
export type NomeIcona = keyof typeof TRATTI;

export function Icona({ nome, misura = 20 }: { nome: NomeIcona; misura?: number }) {
  return (
    <svg className="icona" viewBox="0 0 24 24" width={misura} height={misura} fill="none" stroke="currentColor"
      strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={TRATTI[nome]} /></svg>
  );
}

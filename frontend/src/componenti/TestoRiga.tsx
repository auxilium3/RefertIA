// Una riga della sintesi: il dato in evidenza, il tipo e la provenienza in secondo piano. Il testo non cambia.
const FORMA = /^(.+?: )(.+?)( \([^()]*\d{2}\/\d{2}\/\d{4}\))(.*)$/;

export function TestoRiga({ testo }: { testo: string }) {
  const parti = FORMA.exec(testo);
  if (!parti) return <>{testo}</>;
  const [, tipo, dato, origine, resto] = parti;
  return <><span className="riga-tipo">{tipo}</span><strong>{dato}</strong><span className="riga-origine">{origine}{resto}</span></>;
}

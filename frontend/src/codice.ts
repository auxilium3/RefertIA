// Codice fiscale inventato per i pazienti di prova. La lettera X al posto del comune non è assegnata a
// nessun luogo di nascita: il codice ha la forma giusta ma non può appartenere a una persona reale.
const MESI = "ABCDEHLMPRST";
const pulito = (testo: string) => testo.normalize("NFD").toUpperCase().replace(/[^A-Z]/g, "");

function treLettere(testo: string, eNome: boolean): string {
  const lettere = pulito(testo);
  let consonanti = lettere.replace(/[AEIOU]/g, "");
  if (eNome && consonanti.length > 3) consonanti = consonanti[0]! + consonanti.slice(2);
  return (consonanti + lettere.replace(/[^AEIOU]/g, "") + "XXX").slice(0, 3);
}

export function codiceDiProva(cognome: string, nome: string, nascita: string, casuale = Math.random()): string {
  const [anno = "", mese = "1", giorno = ""] = nascita.split("-");
  const comune = `X${String(Math.floor(casuale * 1000)).padStart(3, "0")}`;
  return treLettere(cognome, false) + treLettere(nome, true) + anno.slice(2) + MESI[Number(mese) - 1] + giorno + comune + "X";
}

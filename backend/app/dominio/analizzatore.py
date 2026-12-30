"""Analizzatore a regole per l'italiano, ispirato a NegEx e ConText (DP 6.7, RF-VER-04).

Ricalcola polarità, certezza e confronto di un'entità dentro la sua frase senza usare il servizio IA:
è il secondo parere indipendente della decisione D4. Le espressioni sono in config/contesto/it.yaml."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .tipi import Certezza, EsitoConfronto, Interpretazione, Polarita


@dataclass(frozen=True)
class _Voce:
    categoria: str
    espressione: str
    schema: re.Pattern
    direzione: str
    finestra: int
    valore: str | None
    polarita: str | None


class Analizzatore:
    def __init__(self, liste: dict):
        articoli = sorted(liste["varianti_a"], key=len, reverse=True)
        self._voci: list[_Voce] = []
        for categoria in ("pseudo_negazione", "negazione", "incertezza", "confronto"):
            for v in liste[categoria]:
                self._voci.append(
                    _Voce(
                        categoria,
                        v["espressione"],
                        self._schema(v["espressione"], articoli),
                        v.get("direzione", "entrambe"),
                        v.get("finestra", 99),
                        v.get("valore"),
                        v.get("polarita"),
                    )
                )
        # Pseudo-negazioni per prime, poi le espressioni più lunghe: ogni tratto di testo si usa una volta.
        self._voci.sort(key=lambda v: (v.categoria != "pseudo_negazione", -len(v.espressione)))
        self._terminatori = [
            re.compile(rf"(?<!\w){re.escape(t)}(?!\w)" if t.isalpha() else re.escape(t)) for t in liste["terminatori"]
        ]

    @staticmethod
    def _schema(espressione: str, articoli: list[str]) -> re.Pattern:
        if espressione.endswith(" rispetto a"):
            finale = "|".join(re.escape(a) + ("" if a.endswith("'") else r"(?!\w)") for a in articoli)
            return re.compile(rf"(?<!\w){re.escape(espressione[:-1])}(?:{finale})")
        return re.compile(rf"(?<!\w){re.escape(espressione)}(?!\w)")

    @staticmethod
    def _posizione(frase: str, entita: str) -> tuple[int, int] | None:
        inizio = frase.find(entita)
        if inizio >= 0:
            return inizio, inizio + len(entita)
        for parola in re.findall(r"\w{4,}", entita):  # la parola principale, se l'entità non è contigua
            m = re.search(rf"(?<!\w){re.escape(parola)}(?!\w)", frase)
            if m:
                return m.span()
        return None

    def analizza(self, frase: str, entita: str) -> Interpretazione | None:
        """None se l'entità non si trova nella frase: in quel caso fallisce già la verifica V2."""
        testo = frase.lower().replace("’", "'")
        posto = self._posizione(testo, entita.lower().replace("’", "'"))
        if posto is None:
            return None
        inizio, fine = posto
        confini = [m.span() for t in self._terminatori for m in t.finditer(testo)]
        occupati = [posto]
        polarita, certezza, confronto, motivi = Polarita.PRESENTE, Certezza.CERTO, None, []
        for voce in self._voci:
            for m in voce.schema.finditer(testo):
                a, b = m.span()
                if any(a < d and c < b for c, d in occupati):
                    continue
                occupati.append((a, b))
                prima = b <= inizio  # espressione prima dell'entità
                tra_a, tra_b = (b, inizio) if prima else (fine, a)
                if any(tra_a <= c < tra_b for c, _ in confini):
                    continue
                if voce.categoria == "confronto":
                    confronto = EsitoConfronto(voce.valore.upper())
                    if voce.polarita:
                        polarita = Polarita(voce.polarita.upper())
                    motivi.append(m[0])
                    continue
                distanza = len(re.findall(r"[\w'/-]+", testo[tra_a:tra_b]))
                if voce.direzione not in ("entrambe", "avanti" if prima else "indietro") or distanza > voce.finestra:
                    continue
                if voce.categoria == "negazione":
                    polarita = Polarita.ASSENTE
                else:
                    certezza = Certezza(voce.valore.upper())
                motivi.append(m[0])
        return Interpretazione(polarita, certezza, confronto, "; ".join(motivi) or "nessuna espressione")

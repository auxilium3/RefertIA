"""Lessico clinico e riconoscimento delle misure nel testo (RF-VER-02, RF-COP-01, RF-COP-02)."""

from __future__ import annotations

import re

_PAROLE_VUOTE = {
    "di",
    "del",
    "dello",
    "della",
    "dei",
    "degli",
    "delle",
    "dell",
    "al",
    "allo",
    "alla",
    "ai",
    "agli",
    "alle",
    "in",
    "nel",
    "nello",
    "nella",
    "nei",
    "nelle",
    "il",
    "lo",
    "la",
    "i",
    "gli",
    "le",
    "un",
    "uno",
    "una",
    "e",
    "a",
    "con",
    "da",
    "per",
    "su",
    "l",
    "all",
    "nell",
}


# Forme di destra e sinistra: un lato scambiato o dimenticato è tra gli errori più pericolosi.
LATI = dict.fromkeys(("destro", "destra", "destri", "destre", "dx"), "lato destro") | dict.fromkeys(
    ("sinistro", "sinistra", "sinistri", "sinistre", "sx", "sn"), "lato sinistro"
)


def parole(testo: str) -> list[str]:
    return re.findall(r"\w+", testo.lower())


def parole_piene(testo: str) -> set[str]:
    return {p for p in parole(testo) if p not in _PAROLE_VUOTE}


def numeri(testo: str) -> set[str]:
    """I numeri scritti in cifre, con il punto decimale: «2,5x3 cm» dà {"2.5", "3"}."""
    return {n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", testo)}


class Lessico:
    def __init__(self, gruppi: dict[str, list[str]], unita_nel_testo: list[str]):
        coppie = [(forma.lower(), gruppo) for gruppo, forme in gruppi.items() for forma in forme]
        coppie.sort(key=lambda c: -len(c[0]))  # prima le forme più lunghe
        self._forme = [(re.compile(rf"(?<!\w){re.escape(f)}(?!\w)"), g) for f, g in coppie]
        unita = "|".join(re.escape(u) for u in sorted(unita_nel_testo, key=len, reverse=True))
        self._misure = re.compile(rf"(?<![\w/,.])(\d+(?:[.,]\d+)?)\s*({unita})(?!\w)")

    def gruppi(self, testo: str) -> set[str]:
        """Gruppi di sinonimi presenti nel testo."""
        resto, trovati = testo.lower(), set()
        for schema, gruppo in self._forme:
            resto, quante = schema.subn("#", resto)
            if quante:
                trovati.add(gruppo)
        return trovati

    def misure(self, testo: str) -> set[str]:
        """Numeri con unità, in forma normalizzata: «1,5 cm» diventa «1.5 cm»."""
        return {f"{n.replace(',', '.')} {u}" for n, u in self._misure.findall(testo)}

    def compare(self, entita: str, frase: str) -> bool:
        """Vero se nella frase compare l'entità, la sua parola principale o un suo sinonimo (V2)."""
        if " ".join(entita.lower().split()) in " ".join(frase.lower().split()):
            return True
        gruppi = self.gruppi(entita)
        if gruppi:
            return gruppi <= self.gruppi(frase)
        principale = next((p for p in parole(entita) if p not in _PAROLE_VUOTE), None)
        return principale is not None and principale in parole(frase)

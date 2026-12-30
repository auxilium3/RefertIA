"""Collegamento tra un confronto datato e l'esame precedente del fascicolo (RF-VER-03)."""

from __future__ import annotations

import re
from datetime import date

from .lessico import parole_piene
from .pseudonimi import MESI


def posizione_data(giorno: date, testo: str) -> int | None:
    """Dove la data è scritta nella frase: «12/03/2026», «12.3.26», «12 marzo 2026»."""
    mese = rf"(?:0?{giorno.month}|{MESI[giorno.month - 1]})"
    anno = f"(?:{giorno.year}|{giorno.year % 100:02d})"
    trovata = re.search(rf"\b0?{giorno.day}[/.\- ]{mese}[/.\- ]{anno}\b", testo.lower())
    return trovata.start() if trovata else None


class EsamiDiConfronto:
    def __init__(self, modalita: dict[str, list[str]]):
        self._modalita = {parola: nome for nome, parole in modalita.items() for parola in parole}
        elenco = "|".join(sorted(map(re.escape, self._modalita), key=len, reverse=True))
        self._schema = re.compile(rf"(?<!\w)({elenco})(?!\w)")

    def _nominate(self, testo: str) -> list[str]:
        return [self._modalita[m] for m in self._schema.findall(testo.lower())]

    def successivo(self, controllo: str, referto, referti: list):
        """Il primo esame fatto dopo il referto, sulla stessa parte del corpo e del tipo nominato nel controllo
        consigliato; se il controllo non nomina nessun tipo, dello stesso tipo del referto (RF-CON-05)."""

        def parte(esame: str | None) -> set[str]:
            return {p for p in parole_piene(esame or "") if p not in self._modalita}

        tipi = self._nominate(controllo) or self._nominate(referto.esame or "")
        dopo = [
            r
            for r in referti
            if r.data_esame
            and r.data_esame > referto.data_esame
            and set(tipi) & set(self._nominate(r.esame or ""))
            and parte(r.esame) & parte(referto.esame)
        ]
        return min(dopo, key=lambda r: r.data_esame, default=None)

    def trova(self, giorno: date, frase: str, referti: list):
        """Il referto di quella data e dello stesso tipo di esame nominato nella frase, se c'è.
        Conta l'esame nominato subito prima della data: «TC invariata rispetto alla RX del 14/11/2026»."""
        nominata = (self._nominate(frase[: posizione_data(giorno, frase) or len(frase)]) or [None])[-1]
        for r in referti:
            tipo = (self._nominate(r.esame or "") or [None])[0]
            if r.data_esame == giorno and (nominata is None or tipo is None or tipo == nominata):
                return r
        return None

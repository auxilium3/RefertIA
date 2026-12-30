"""Dati scritti come «Etichetta: valore»: più etichette sulla stessa riga e date in formati diversi (RF-IMP-08)."""

from __future__ import annotations

import re
from datetime import datetime

_MESI = (
    "gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno",
    "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre",
)  # fmt: skip
_GIORNO = (
    r"(?:(?P<g>\d{1,2})(?P<sep>[/.\-])(?P<m>\d{1,2})(?P=sep)(?P<a>\d{4})"
    r"|(?P<a2>\d{4})-(?P<m2>\d{2})-(?P<g2>\d{2})"
    rf"|(?P<g3>\d{{1,2}})°?\s+(?P<mese>{'|'.join(_MESI)})\s+(?P<a3>\d{{4}}))(?!\d)"
)
_ORA = r"(?:[\sT,]*(?:alle\s+)?(?:ore\s+)?(?P<h>\d{1,2})[:.](?P<min>\d{2}))?"
_DATA = re.compile(_GIORNO + _ORA, re.IGNORECASE)
_CODICE = re.compile(r"[A-Z]{6}[\dL-V]{2}[A-Z][\dL-V]{2}[A-Z][\dL-V]{3}[A-Z]", re.IGNORECASE)
_CON_DATA = ("data_nascita", "data_esame", "data_firma")


def leggi_data(testo: str | None) -> datetime | None:
    """«02/12/2026», «2-12-2026 ore 16.30» e «2 dicembre 2026». Una data impossibile non viene aggiustata."""
    m = _DATA.match((testo or "").strip())
    if not m:
        return None
    mese = _MESI.index(m["mese"].lower()) + 1 if m["mese"] else int(m["m"] or m["m2"])
    try:
        return datetime(
            int(m["a"] or m["a2"] or m["a3"]), mese, int(m["g"] or m["g2"] or m["g3"]), int(m["h"] or 0),
            int(m["min"] or 0),
        )  # fmt: skip
    except ValueError:
        return None


class Etichette:
    def __init__(self, campi: dict[str, list[str]]):
        """campi: per ogni campo, i nomi con cui può essere scritto."""
        self._campi = {nome.lower(): campo for campo, nomi in campi.items() for nome in nomi}
        nomi = "|".join(re.escape(n) for n in sorted(self._campi, key=len, reverse=True))
        self._etichetta = re.compile(rf"(?<!\w)(?P<nome>{nomi})(?P<due_punti>\s*:)?(?!\w)\s*", re.IGNORECASE)

    def campo(self, nome: str) -> str | None:
        return self._campi.get(nome.strip().lower().replace("’", "'"))

    def trova(self, riga: str) -> dict[str, str]:
        """I dati di una riga che comincia con un'etichetta: «Paziente: Mario Rossi Nato il 14/05/1958» ne ha due.
        I due punti possono mancare solo prima di una data o di un codice fiscale."""
        riga = riga.strip()
        trovate = [m for m in self._etichetta.finditer(riga.replace("’", "'")) if self._vale(m)]
        if not trovate or trovate[0].start() != 0:
            return {}
        valori: dict[str, str] = {}
        for m, dopo in zip(trovate, [*trovate[1:], None], strict=True):
            valore = riga[m.end() : dopo.start() if dopo else None]
            valori.setdefault(self._campi[m["nome"].lower()], valore.strip(" \t,;|-–"))
        return valori

    def _vale(self, m: re.Match) -> bool:
        if m["due_punti"]:
            return True
        campo, seguito = self._campi[m["nome"].lower()], m.string[m.end() :]
        return bool(
            (campo in _CON_DATA and _DATA.match(seguito)) or (campo == "codice_fiscale" and _CODICE.match(seguito))
        )


def e_un_codice(testo: str) -> bool:
    return bool(_CODICE.fullmatch(re.sub(r"\s+", "", testo)))

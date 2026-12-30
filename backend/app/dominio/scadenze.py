"""Data entro cui è previsto un controllo consigliato (RF-CON-05).

È solo un conto sul calendario: data del referto più l'intervallo scritto dal radiologo. Se l'intervallo non
è scritto, o è scritto in un modo non previsto, non si calcola nulla."""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date, timedelta

_NUMERI = {
    "un": 1, "uno": 1, "una": 1, "due": 2, "tre": 3, "quattro": 4, "cinque": 5, "sei": 6, "sette": 7, "otto": 8,
    "nove": 9, "dieci": 10, "dodici": 12, "quindici": 15, "diciotto": 18, "venti": 20, "trenta": 30,
}  # fmt: skip
_INTERVALLO = re.compile(
    rf"(?<!\w)(?:a|ad|entro|tra|fra|dopo)\s+(?:circa\s+)?(\d{{1,3}}|{'|'.join(_NUMERI)})(?:\s*[-/]\s*(\d{{1,3}}))?\s+"
    r"(giorn[oi]|settiman[ae]|mes[ei]|ann[oi])(?!\w)"
)


def _aggiungi_mesi(giorno: date, mesi: int) -> date:
    """Il 31 agosto più sei mesi è l'ultimo giorno di febbraio."""
    anno, mese = divmod(giorno.year * 12 + giorno.month - 1 + mesi, 12)
    return date(anno, mese + 1, min(giorno.day, monthrange(anno, mese + 1)[1]))


def scadenza(controllo: str, data_referto: date | None) -> date | None:
    """«controllo TC a 6 mesi» in un referto del 12/03/2026 dà il 12/09/2026; di «6-12 mesi» conta il primo."""
    trovato = _INTERVALLO.search(controllo.lower())
    if trovato is None or data_referto is None:
        return None
    quanti = int(trovato[1]) if trovato[1].isdigit() else _NUMERI[trovato[1]]
    unita = trovato[3][:4]
    try:
        if unita == "gior":
            return data_referto + timedelta(days=quanti)
        if unita == "sett":
            return data_referto + timedelta(weeks=quanti)
        return _aggiungi_mesi(data_referto, quanti * (12 if unita.startswith("ann") else 1))
    except (OverflowError, ValueError):
        return None

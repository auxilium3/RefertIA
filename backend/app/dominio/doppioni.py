"""Referti con lo stesso contenuto in due file diversi, per esempio un PDF e la sua copia in CSV (RF-IMP-07).

L'impronta del file riconosce solo le copie identiche byte per byte; qui si confronta ciò che c'è scritto."""

from __future__ import annotations

from collections.abc import Hashable


def _contenuto(referto, valori: list, frasi: list) -> Hashable | None:
    if valori:
        risultati = frozenset((v.loinc or v.parametro.lower(), v.operatore, v.valore, v.unita) for v in valori)
        return referto.data_esame, referto.data_firma, risultati
    if frasi:
        return referto.data_esame, tuple(" ".join(f.testo.lower().split()) for f in frasi)
    return None


def copie(referti: list, valori: list, frasi: list) -> dict:
    """Per ogni referto che ripete il contenuto di uno importato prima: identificativo -> referto già presente.

    valori: solo quelli letti dal file, senza le correzioni del medico."""
    primi, trovate = {}, {}
    for r in sorted(referti, key=lambda r: r.importato_il):
        sue = sorted((f for f in frasi if f.referto_id == r.id), key=lambda f: f.numero)
        chiave = _contenuto(r, [v for v in valori if v.referto_id == r.id], sue)
        if chiave is None:
            continue
        if chiave in primi:
            trovate[r.id] = primi[chiave]
        else:
            primi[chiave] = r
    return trovate

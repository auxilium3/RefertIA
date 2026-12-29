"""Pseudonimizzazione del testo inviato al servizio IA (RNF-PRI-02).

Ogni segnaposto è lungo quanto il testo che sostituisce, così le posizioni delle citazioni valgono
anche sul testo originale (UML 4.2)."""

from __future__ import annotations

import re
from datetime import date

MESI = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)


# Altri dati personali che possono comparire nel testo: posta elettronica, codici fiscali, telefoni, medici.
_ALTRI = (
    re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"),
    re.compile(r"(?<!\w)[A-Za-z]{6}\d{2}[A-Za-z]\d{2}[A-Za-z]\d{3}[A-Za-z](?!\w)"),
    re.compile(r"(?<![\w.,/])(?:\+39[ .-]?)?(?:3\d{2}|0\d{1,3})[ ./-]?\d{5,8}(?![\w/])"),
    re.compile(r"(?<=\s)[A-ZÀ-Ý][\w'’-]+(?:\s+[A-ZÀ-Ý][\w'’-]+){0,2}"),
)
_TITOLO = re.compile(r"(?<!\w)(?:dott|dr|prof)(?:\.ssa|\.|ssa\.?)(?=\s)", re.IGNORECASE)


def _maschera(testo: str) -> str:
    return re.sub(r"\w", "X", testo)


def pseudonimizza(testo: str, nome: str, cognome: str, codice_fiscale: str, data_nascita: date) -> str:
    d = data_nascita
    date_possibili = {
        f"{g}{s}{m}{s}{a}"
        for s in "/.-"
        for g in (f"{d.day:02d}", str(d.day))
        for m in (f"{d.month:02d}", str(d.month))
        for a in (str(d.year), f"{d.year % 100:02d}")
    }
    date_possibili |= {d.isoformat(), f"{d.day} {MESI[d.month - 1]} {d.year}"}
    parti = {p for intero in (nome, cognome) for p in (intero, *intero.split()) if len(p) > 1}
    da_togliere = {codice_fiscale, codice_fiscale.lower()} | date_possibili
    for p in parti:  # «Rossi» e «ROSSI», non «rossi»: un aggettivo comune non è un cognome
        da_togliere |= {p, p.upper(), p.title()}
    for pezzo in sorted(da_togliere, key=len, reverse=True):
        testo = re.sub(rf"(?<!\w){re.escape(pezzo)}(?!\w)", lambda m: _maschera(m[0]), testo)
    *generici, nomi = _ALTRI
    for schema in generici:
        testo = schema.sub(lambda m: _maschera(m[0]), testo)
    for titolo in list(_TITOLO.finditer(testo)):  # «Dott.ssa Laura Esempio»: il titolo resta, il nome no
        if nome_medico := nomi.match(testo, titolo.end() + 1):
            a, b = nome_medico.span()
            testo = testo[:a] + _maschera(testo[a:b]) + testo[b:]
    return testo

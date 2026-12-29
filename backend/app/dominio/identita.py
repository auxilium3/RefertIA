"""Il referto è davvero di questo paziente? Confronto tra intestazione e anagrafica (RF-IMP-07).

Un dato che smentisce l'anagrafica ferma la lettura; un dato mancante o scritto in modo diverso produce
un avviso, che il medico trova nella coda di revisione."""

from __future__ import annotations

import re
import unicodedata
from datetime import date

from .tipi import Metadati


def normalizza_codice(codice: str) -> str:
    return re.sub(r"\s+", "", codice).upper()


def _parole(nome: str) -> list[str]:
    """«D'Àngelo» diventa ["d", "angelo"]: maiuscole, accenti e apostrofi non contano."""
    senza_accenti = "".join(c for c in unicodedata.normalize("NFKD", nome) if not unicodedata.combining(c))
    return re.findall(r"[^\W\d_]+", senza_accenti.lower())


def stesso_nome(scritto: str, nome: str, cognome: str) -> bool:
    """Vero se nel testo compaiono il cognome e almeno un nome, in qualsiasi ordine."""
    lette = _parole(scritto)
    forme = {*lette, *(a + b for a, b in zip(lette, lette[1:], strict=False))}  # «De Luca» e «Deluca»

    def presente(parti: list[str]) -> bool:
        return "".join(parti) in forme or all(p in forme for p in parti)

    nomi = _parole(nome)
    return presente(_parole(cognome)) and any(p in forme for p in (*nomi, "".join(nomi)))


MANCA_LA_DATA = "manca la data dell'esame"


def data_dell_esame(m: Metadati) -> tuple[date | None, str | None]:
    """Se la data dell'esame non è scritta si usa quella della firma, con un avviso per il medico (RF-IMP-08)."""
    if m.data_esame or not m.data_firma:
        return m.data_esame, None
    firma = m.data_firma.date()
    return firma, f"la data dell'esame non è scritta: è stata usata quella della firma, {firma:%d/%m/%Y}"


def controlla_identita(
    m: Metadati, nome: str, cognome: str, codice_fiscale: str, data_nascita: date, oggi: date
) -> tuple[str | None, list[str]]:
    """Restituisce il motivo per cui il referto non si può leggere, oppure None, e gli avvisi."""
    if m.codice_fiscale and normalizza_codice(m.codice_fiscale) != codice_fiscale:
        return "il codice fiscale scritto nel referto non è quello del paziente", []
    if m.data_esame is None:
        return MANCA_LA_DATA, []
    if m.data_esame > oggi:
        return f"la data dell'esame ({m.data_esame:%d/%m/%Y}) è nel futuro", []
    if m.data_esame < data_nascita:
        return f"la data dell'esame ({m.data_esame:%d/%m/%Y}) precede la nascita del paziente", []

    diversi = []
    if m.paziente and not stesso_nome(m.paziente, nome, cognome):
        diversi.append("il nome")
    if m.data_nascita and m.data_nascita != data_nascita:
        diversi.append("la data di nascita")
    if m.codice_fiscale:
        return None, [f"{x} nel referto non corrisponde all'anagrafica del paziente" for x in diversi]
    if diversi:
        return f"manca il codice fiscale e {' e '.join(diversi)} non corrisponde al paziente", []
    manca = "manca il codice fiscale" if m.paziente else "mancano il nome del paziente e il codice fiscale"
    return None, [f"nel referto {manca}: controllare che sia di questo paziente"]

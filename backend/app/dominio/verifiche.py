"""Verifiche V1-V3 sui reperti estratti dal servizio IA (DP 6.7, RF-VER)."""

from __future__ import annotations

import re
from datetime import date
from typing import Protocol

from .analizzatore import Analizzatore
from .confronti import posizione_data
from .lessico import LATI, Lessico, numeri, parole, parole_piene
from .tipi import (
    Certezza,
    EsitoConfronto,
    EsitoControllo,
    EsitoVerifica,
    FraseReferto,
    Interpretazione,
    Polarita,
    TipoVerifica,
)

OK, NO = EsitoVerifica.SUPERATA, EsitoVerifica.FALLITA


class DatiReperto(Protocol):
    citazione: str
    inizio: int
    fine: int
    entita: str
    sede: str | None
    polarita: Polarita
    certezza: Certezza
    confronto: EsitoConfronto | None
    data_confronto: date | None
    follow_up: str | None


def verifica_esistenza(r: DatiReperto, testo_referto: str, frase: FraseReferto) -> EsitoControllo:
    """V1: il testo nella posizione indicata è la citazione, e sta nella frase indicata."""
    if not r.citazione or testo_referto[r.inizio : r.fine] != r.citazione:
        return EsitoControllo(TipoVerifica.V1, NO, "la citazione non compare nella frase indicata")
    if not (frase.inizio <= r.inizio and r.fine <= frase.fine):
        return EsitoControllo(TipoVerifica.V1, NO, "la citazione non appartiene alla frase indicata")
    return EsitoControllo(TipoVerifica.V1, OK)


def _estranee(testo: str, frase: str, lessico: Lessico) -> list[str]:
    """Parole del testo che la frase non contiene, nemmeno declinate o come sinonimo del lessico."""
    nella_frase = parole(frase)
    radici = {p[:5] for p in nella_frase if len(p) >= 5}
    gruppi = lessico.gruppi(frase)
    return sorted(
        p
        for p in parole_piene(testo) - set(nella_frase)
        if not p[0].isdigit() and p[:5] not in radici and not (lessico.gruppi(p) and lessico.gruppi(p) <= gruppi)
    )


def _stessa_parola(a: str, b: str) -> bool:
    """«destro» e «destra», «intestino» e «intestinali»: cambia solo la fine della parola."""
    corta = min(len(a), len(b))
    return corta >= 4 and abs(len(a) - len(b)) <= 3 and a[: corta - 1] == b[: corta - 1]


def _sede_estranea(sede: str, frase: str, lessico: Lessico) -> list[str]:
    """Parole della sede che la frase non contiene, nemmeno declinate. Sigle e numeri («S6») devono essere identici."""
    nella_frase, gruppi, lati = parole(frase), lessico.gruppi(frase), _lato(frase)

    def scritta(p: str) -> bool:
        if p in nella_frase:
            return True
        if p in LATI:
            return LATI[p] in lati
        if any(c.isdigit() for c in p):
            return False
        suoi = lessico.gruppi(p)
        if suoi and suoi <= gruppi:
            return True
        # «colecisti» e «colecistite» si somigliano, ma per il lessico sono termini diversi
        simili = [q for q in nella_frase if _stessa_parola(p, q)]
        return any(not (suoi and lessico.gruppi(q)) for q in simili)

    return sorted(p for p in parole_piene(sede) if not scritta(p))


def _lato(testo: str) -> set[str]:
    return {LATI[p] for p in parole(testo) if p in LATI}


def _lato_scambiato(r: DatiReperto, frase: str) -> bool:
    """In una frase con destra e sinistra, il lato del reperto deve essere quello scritto accanto a lui.

    «Nodulo al polmone destro, cisti al rene sinistro»: il nodulo non può risultare a sinistra."""
    lato = _lato(f"{r.entita} {r.sede or ''}")
    if len(lato) != 1 or len(_lato(frase)) != 2:
        return False
    termini = parole_piene(r.entita) - LATI.keys()
    tratti = [t for t in re.split(r"[,;:]|(?<!\w)(?:e|ed|mentre|ma)(?!\w)", frase.lower()) if termini & set(parole(t))]
    vicini = [_lato(t) for t in tratti]
    if any(lato <= v for v in vicini):
        return False
    if any(vicini):
        return True
    scritta = " ".join(parole(r.sede or r.entita))  # il lato non è accanto al reperto: conta la sede per intero
    return scritta not in " ".join(parole(frase))


def verifica_attribuzione(r: DatiReperto, frase: FraseReferto, lessico: Lessico) -> EsitoControllo:
    """V2: entità, misure, sede, lato, controllo consigliato e data del confronto sono scritti nella frase."""

    def fallita(motivo: str) -> EsitoControllo:
        return EsitoControllo(TipoVerifica.V2, NO, motivo)

    if not lessico.compare(r.entita, frase.testo):
        return fallita(f"«{r.entita}» non compare nella frase citata")
    if estranee := _estranee(r.entita, frase.testo, lessico):
        return fallita(f"il reperto contiene parole assenti dalla frase: {', '.join(estranee)}")
    if r.sede and (mancanti := _sede_estranea(r.sede, frase.testo, lessico)):
        return fallita(f"la sede contiene parole assenti dalla frase: {', '.join(mancanti)}")
    if inventati := numeri(f"{r.entita} {r.sede or ''}") - numeri(frase.testo):
        return fallita(f"la misura {', '.join(sorted(inventati))} non è scritta nella frase citata")
    if _lato_scambiato(r, frase.testo):
        return fallita("il lato (destro o sinistro) non è quello scritto accanto al reperto")
    if r.follow_up and (numeri(r.follow_up) - numeri(frase.testo) or _estranee(r.follow_up, frase.testo, lessico)):
        return fallita(f"il controllo consigliato «{r.follow_up}» non è scritto così nella frase citata")
    if r.data_confronto and posizione_data(r.data_confronto, frase.testo) is None:
        return fallita("la data dell'esame di confronto non compare nella frase citata")
    return EsitoControllo(TipoVerifica.V2, OK)


def verifica_interpretazione(
    r: DatiReperto, frase: FraseReferto, analizzatore: Analizzatore
) -> tuple[EsitoControllo | None, Interpretazione | None]:
    """V3: confronta gli attributi del servizio IA con quelli ricalcolati dall'analizzatore a regole."""
    atteso = analizzatore.analizza(frase.testo, r.entita)
    if atteso is None:
        return None, None
    diversi = [
        nome
        for nome, a, b in (
            ("polarità", r.polarita, atteso.polarita),
            ("certezza", r.certezza, atteso.certezza),
            ("confronto", r.confronto, atteso.confronto),
        )
        if a != b
    ]
    if diversi:
        return EsitoControllo(TipoVerifica.V3, EsitoVerifica.DISCORDANZA, f"differenza su {', '.join(diversi)}"), atteso
    return EsitoControllo(TipoVerifica.V3, OK), atteso

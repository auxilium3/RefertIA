"""Regole di gravità, registro di audit e indicatori. Solo per il responsabile clinico."""

from __future__ import annotations

import uuid
from datetime import date

from fastapi import APIRouter, Query, status

from ..configurazione import configurazione
from ..servizi import audit, regole
from . import viste
from .dipendenze import ResponsabileCorrente, Sessione

router = APIRouter(tags=["regole e audit"])


@router.get("/regole")
def elenco(s: Sessione, _: ResponsabileCorrente):
    return [viste.regola(r) for r in regole.elenco(s)]


@router.get("/regole/parametri")
def parametri(_: ResponsabileCorrente):
    """Parametri e unità su cui si può definire una regola."""
    return [
        {"loinc": p.loinc, "nome": p.nome, "unita": list(p.unita_ammesse)}
        for p in configurazione().dizionario.per_loinc.values()
    ]


@router.post("/regole", status_code=status.HTTP_201_CREATED)
def proponi(proposta: regole.PropostaRegola, s: Sessione, responsabile: ResponsabileCorrente):
    """Nuova regola, o nuova versione di un codice esistente. Resta proposta e non si applica."""
    return viste.regola(regole.proponi(s, responsabile, proposta))


@router.get("/regole/{regola_id}/impatto")
def impatto(regola_id: uuid.UUID, s: Sessione, _: ResponsabileCorrente):
    """Effetto della proposta sui valori in archivio, prima di approvarla (RF-GRA-09). Solo conteggi."""
    return regole.impatto(s, regola_id)


@router.post("/regole/{regola_id}/approva")
def approva(regola_id: uuid.UUID, s: Sessione, responsabile: ResponsabileCorrente):
    return viste.regola(regole.approva(s, responsabile, regola_id))


@router.get("/audit")
def registro(
    s: Sessione,
    _: ResponsabileCorrente,
    utente: str | None = None,
    dal: date | None = None,
    al: date | None = None,
    azione: str | None = None,
    pagina: int = Query(0, ge=0, le=100_000),
    quante: int = Query(50, ge=1, le=200),
):
    totale, voci = audit.cerca(s, utente, dal, al, azione, pagina, quante)
    return {"totale": totale, "azioni": audit.AZIONI, "voci": [viste.voce(v) for v in voci]}


@router.get("/indicatori")
def indicatori(s: Sessione, _: ResponsabileCorrente, dal: date | None = None, al: date | None = None):
    return audit.indicatori(s, dal, al)

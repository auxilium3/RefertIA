"""Anagrafica dei pazienti: la usano il medico e l'amministratore. Non espone dati clinici."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, status
from pydantic import BaseModel, ConfigDict, Field

from ..servizi import anagrafica, pazienti
from ..servizi.elaborazione import elabora
from . import viste
from .dipendenze import MedicoOAmministratore, Sessione

router = APIRouter(prefix="/anagrafica", tags=["anagrafica"])


@router.get("")
def elenco(s: Sessione, _: MedicoOAmministratore):
    """Solo i dati anagrafici: l'amministratore non accede a referti e sintesi (SR 2.1)."""
    return [viste.paziente(p) for p in pazienti.elenco(s)]


@router.post("", status_code=status.HTTP_201_CREATED)
def registra(dati: pazienti.NuovoPaziente, s: Sessione, utente: MedicoOAmministratore):
    return viste.paziente(pazienti.registra(s, utente, dati))


@router.patch("/{paziente_id}")
def modifica(
    paziente_id: uuid.UUID,
    dati: pazienti.NuovoPaziente,
    s: Sessione,
    utente: MedicoOAmministratore,
    lavori: BackgroundTasks,
):
    """Corregge i dati anagrafici (RF-PAZ-02). I referti già importati si riconfrontano con i nuovi dati."""
    paziente, sintesi = anagrafica.modifica(s, utente, paziente_id, dati)
    if sintesi is not None:
        lavori.add_task(elabora, sintesi.id)
    return viste.paziente(paziente)


@router.get("/eliminati")
def eliminati(s: Sessione, _: MedicoOAmministratore):
    return [
        viste.paziente(p) | {"eliminato_il": p.eliminato_il, "motivo": p.motivo_eliminazione}
        for p in anagrafica.eliminati(s)
    ]


class Eliminazione(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    motivo: str = Field(min_length=3, max_length=500)


@router.post("/{paziente_id}/eliminazione")
def elimina(paziente_id: uuid.UUID, dati: Eliminazione, s: Sessione, utente: MedicoOAmministratore):
    """Toglie il paziente dagli elenchi (RF-PAZ-03). Referti e sintesi restano nell'archivio."""
    return viste.paziente(anagrafica.elimina(s, utente, paziente_id, dati.motivo))


@router.post("/{paziente_id}/ripristino")
def ripristina(paziente_id: uuid.UUID, s: Sessione, utente: MedicoOAmministratore):
    return viste.paziente(anagrafica.ripristina(s, utente, paziente_id))

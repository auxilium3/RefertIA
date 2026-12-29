"""Accesso e gestione degli account (RF-AUT)."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..dominio.tipi import Ruolo
from ..impostazioni import impostazioni
from ..servizi import utenti
from .dipendenze import AmministratoreCorrente, Corrente, Sessione

router = APIRouter(tags=["accesso e account"])


class Credenziali(BaseModel):
    username: str
    password: str


class NuovoAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[a-z0-9][a-z0-9._-]{2,79}$")]
    password: str = Field(max_length=200)
    ruolo: Ruolo


class StatoAccount(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attivo: bool


class CambioPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    attuale: str = Field(max_length=200)
    nuova: str = Field(max_length=200)


class NuovaPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(max_length=200)


def _vista(u) -> dict:
    return {"id": u.id, "username": u.username, "ruolo": u.ruolo, "attivo": u.attivo}


@router.post("/auth/login")
def login(c: Credenziali, s: Sessione):
    """Restituisce un token con ruolo e scadenza."""
    esito = utenti.accedi(s, c.username, c.password)
    if esito is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "nome utente o password non validi")
    utente, token = esito
    return _sessione(token) | {"utente": _vista(utente)}


def _sessione(token: str) -> dict:
    return {"token": token, "scade_tra_minuti": impostazioni().jwt_durata_minuti}


@router.post("/auth/rinnovo")
def rinnova(utente: Corrente):
    """Un token nuovo per chi sta ancora lavorando: lo chiede l'utente prima della scadenza (RNF-SEC-03)."""
    return _sessione(utenti.crea_token(utente))


@router.post("/auth/password")
def cambia_password(dati: CambioPassword, s: Sessione, utente: Corrente):
    """Ognuno cambia la propria password; le altre sessioni dello stesso account si chiudono (RF-AUT-05)."""
    return _sessione(utenti.cambia_password(s, utente, dati.attuale, dati.nuova))


@router.get("/auth/me")
def chi_sono(utente: Corrente):
    return _vista(utente)


@router.get("/utenti")
def elenco(s: Sessione, _: AmministratoreCorrente):
    return [_vista(u) for u in utenti.elenco(s)]


@router.post("/utenti", status_code=status.HTTP_201_CREATED)
def crea(dati: NuovoAccount, s: Sessione, amministratore: AmministratoreCorrente):
    """Un account ha sempre un solo ruolo: senza ruolo la richiesta è rifiutata (RF-AUT-03)."""
    return _vista(utenti.crea(s, amministratore, dati.username, dati.password, dati.ruolo))


@router.patch("/utenti/{utente_id}")
def modifica(utente_id: uuid.UUID, dati: StatoAccount, s: Sessione, amministratore: AmministratoreCorrente):
    """Disattiva o riattiva un account; le sue voci di audit restano (RF-AUT-04)."""
    return _vista(utenti.imposta_attivo(s, amministratore, utente_id, dati.attivo))


@router.post("/utenti/{utente_id}/password")
def reimposta(utente_id: uuid.UUID, dati: NuovaPassword, s: Sessione, amministratore: AmministratoreCorrente):
    """Password nuova per chi l'ha dimenticata (RF-AUT-05)."""
    return _vista(utenti.reimposta_password(s, amministratore, utente_id, dati.password))

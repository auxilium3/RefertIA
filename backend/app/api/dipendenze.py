"""Dipendenze degli endpoint: sessione del database, utente autenticato e controllo del ruolo (RNF-SEC-04)."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..dominio.tipi import Ruolo
from ..persistenza.base import sessione
from ..persistenza.modelli import Utente
from ..servizi import utenti

Sessione = Annotated[Session, Depends(sessione)]
_bearer = HTTPBearer(auto_error=False)


def utente_corrente(
    s: Sessione, credenziali: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]
) -> Utente:
    utente = utenti.utente_del_token(s, credenziali.credentials) if credenziali else None
    if utente is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "accesso richiesto o sessione scaduta", {"WWW-Authenticate": "Bearer"}
        )
    return utente


def con_ruolo(*ammessi: Ruolo):
    def controlla(utente: Annotated[Utente, Depends(utente_corrente)]) -> Utente:
        if utente.ruolo not in ammessi:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "il ruolo dell'utente non consente questa operazione")
        return utente

    return controlla


Corrente = Annotated[Utente, Depends(utente_corrente)]
MedicoCorrente = Annotated[Utente, Depends(con_ruolo(Ruolo.MEDICO))]
ResponsabileCorrente = Annotated[Utente, Depends(con_ruolo(Ruolo.RESPONSABILE_CLINICO))]
AmministratoreCorrente = Annotated[Utente, Depends(con_ruolo(Ruolo.AMMINISTRATORE))]
MedicoOAmministratore = Annotated[Utente, Depends(con_ruolo(Ruolo.MEDICO, Ruolo.AMMINISTRATORE))]

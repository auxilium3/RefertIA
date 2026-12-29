"""Modifica dei dati di un paziente ed eliminazione dall'elenco (RF-PAZ-02, RF-PAZ-03).

Cambiare nome, codice fiscale o data di nascita può smentire i referti già letti, oppure rendere leggibili
quelli bloccati da un errore di battitura: per questo l'identità di ogni referto si ricontrolla."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..dominio.tipi import StatoReferto
from ..persistenza.modelli import Paziente, Referto, Sintesi, Utente, adesso
from . import audit
from .elaborazione import identita_del_file
from .errori import Conflitto, NonTrovato
from .importazione import nel_fascicolo, nuova_sintesi, sintesi_ferma
from .pazienti import NuovoPaziente, codice_occupato, in_elenco

CAMPI = {
    "cognome": "cognome",
    "nome": "nome",
    "codice_fiscale": "codice fiscale",
    "data_nascita": "data di nascita",
}


def modifica(
    s: Session, utente: Utente, paziente_id: uuid.UUID, dati: NuovoPaziente
) -> tuple[Paziente, Sintesi | None]:
    """Restituisce il paziente e, se qualche referto va riletto o segnalato in modo diverso, la nuova sintesi."""
    paziente = in_elenco(s.get(Paziente, paziente_id, with_for_update=True))
    cambiati = [nome for campo, nome in CAMPI.items() if getattr(paziente, campo) != getattr(dati, campo)]
    if not cambiati:
        return paziente, None
    if motivo := codice_occupato(s, dati.codice_fiscale, paziente.id):
        raise Conflitto(motivo)
    sintesi_ferma(s, paziente)
    da_ricomporre = _ricontrolla(nel_fascicolo(s, paziente), paziente, dati)
    prima = paziente.codice_fiscale
    for campo in CAMPI:
        setattr(paziente, campo, getattr(dati, campo))
    # Nel registro vanno i nomi dei campi, non i dati personali; il codice serve a ritrovare le voci precedenti.
    precedente = f"; codice precedente {prima}" if prima != dati.codice_fiscale else ""
    dettagli = f"modificati: {', '.join(cambiati)}{precedente}"
    audit.registra(s, utente, "MODIFICA_PAZIENTE", f"paziente {dati.codice_fiscale}", dettagli)
    try:
        s.flush()
        sintesi = nuova_sintesi(s, paziente) if da_ricomporre else None
        s.commit()
    except IntegrityError as e:  # due modifiche simultanee
        s.rollback()
        raise Conflitto("esiste già un paziente con questo codice fiscale") from e
    return paziente, sintesi


def _ricontrolla(referti: list[Referto], prima: Paziente, dopo: NuovoPaziente) -> bool:
    """Vero se la sintesi va ricomposta: un referto è tornato leggibile o i suoi avvisi sono cambiati."""
    smentiti, da_ricomporre = [], False
    for r in referti:
        if r.stato not in (StatoReferto.COMPLETATA, StatoReferto.NON_INTERPRETATO):
            continue
        vecchia, nuova = identita_del_file(r, prima), identita_del_file(r, dopo)
        if vecchia is None or nuova is None or vecchia == nuova:
            continue
        if r.stato == StatoReferto.NON_INTERPRETATO:
            if r.dettaglio_stato == vecchia[0]:
                r.stato, r.dettaglio_stato = (
                    (StatoReferto.NON_INTERPRETATO, nuova[0]) if nuova[0] else (StatoReferto.IN_CORSO, None)
                )
                da_ricomporre = True
        elif nuova[0]:
            smentiti.append(r.nome_file)
        else:
            altri = [x for x in (r.dettaglio_stato or "").split("; ") if x and x not in vecchia[1]]
            r.dettaglio_stato = "; ".join([*altri, *nuova[1]]) or None
            da_ricomporre = True
    if smentiti:
        raise Conflitto(
            f"i nuovi dati non corrispondono a quelli scritti in {', '.join(smentiti)}: "
            "se il referto è di un'altra persona va prima tolto dal fascicolo"
        )
    return da_ricomporre


def eliminati(s: Session) -> list[Paziente]:
    fuori = select(Paziente).where(Paziente.eliminato_il.is_not(None))
    return list(s.scalars(fuori.order_by(Paziente.eliminato_il.desc())))


def elimina(s: Session, utente: Utente, paziente_id: uuid.UUID, motivo: str) -> Paziente:
    """Il paziente esce dagli elenchi con referti e sintesi, che restano nell'archivio e si possono ripristinare."""
    paziente = in_elenco(s.get(Paziente, paziente_id, with_for_update=True))
    sintesi_ferma(s, paziente)
    paziente.eliminato_il, paziente.motivo_eliminazione = adesso(), motivo
    audit.registra(s, utente, "ELIMINAZIONE_PAZIENTE", f"paziente {paziente.codice_fiscale}", f"motivo: {motivo}")
    s.commit()
    return paziente


def ripristina(s: Session, utente: Utente, paziente_id: uuid.UUID) -> Paziente:
    paziente = s.get(Paziente, paziente_id, with_for_update=True)
    if paziente is None:
        raise NonTrovato("paziente non trovato")
    if paziente.eliminato_il is None:
        raise Conflitto("il paziente è già in elenco")
    paziente.eliminato_il = paziente.motivo_eliminazione = None
    audit.registra(s, utente, "RIPRISTINO_PAZIENTE", f"paziente {paziente.codice_fiscale}")
    s.commit()
    return paziente

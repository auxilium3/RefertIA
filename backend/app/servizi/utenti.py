"""Account, password e token di sessione (RF-AUT, RNF-SEC-01, RNF-SEC-03)."""

from __future__ import annotations

import uuid
from datetime import timedelta

import bcrypt
import jwt
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..dominio.tipi import Ruolo
from ..impostazioni import impostazioni
from ..persistenza.modelli import CLASSE_DEL_RUOLO, Utente, adesso
from . import audit, tentativi
from .errori import Conflitto, NonTrovato, NonValido, TroppiTentativi

_ALGORITMO = "HS256"
# Hash usato quando l'utente non esiste, così la risposta richiede lo stesso tempo.
_HASH_FITTIZIO = bcrypt.hashpw(b"nessuno", bcrypt.gensalt())


def cifra(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(impostazioni().bcrypt_costo)).decode()


def _coincide(password: str, utente: Utente | None) -> bool:
    return bcrypt.checkpw(password.encode()[:72], utente.password_hash.encode() if utente else _HASH_FITTIZIO)


def controlla_password(password: str, username: str) -> None:
    """Regole per una password nuova (RNF-SEC-01). bcrypt usa solo i primi 72 byte: oltre si rifiuta."""
    if len(password) < 10:
        raise NonValido("la password deve avere almeno 10 caratteri")
    if len(password.encode()) > 72:
        raise NonValido("la password è troppo lunga: al massimo 72 caratteri, meno se contiene accenti")
    if len(set(password)) < 5 or "\x00" in password:
        raise NonValido("la password è troppo semplice: usare almeno 5 caratteri diversi")
    if username.lower() in password.lower():
        raise NonValido("la password non può contenere il nome utente")


def _prova(s: Session, username: str, password: str) -> Utente | None:
    """L'account, se la password è giusta e l'account è attivo. Conta e registra le prove sbagliate (RF-AUT-06)."""
    with tentativi.turno(username):
        if secondi := tentativi.attesa(username):
            raise TroppiTentativi(secondi)
        utente = s.scalar(select(Utente).where(Utente.username == username))
        corretta = _coincide(password, utente)
        if utente is not None and corretta and utente.attivo:
            tentativi.azzera(username)
            return utente
        tentativi.segna_errore(username)
    if utente is not None:
        motivo = "account disattivato" if corretta else "password sbagliata"
        audit.registra(s, utente, "ACCESSO_RIFIUTATO", f"account {utente.username}", motivo)
        s.commit()
    return None


def accedi(s: Session, username: str, password: str) -> tuple[Utente, str] | None:
    # La tastiera del telefono mette la maiuscola all'inizio.
    utente = _prova(s, username.strip().lower(), password)
    if utente is None:
        return None
    audit.registra(s, utente, "ACCESSO", f"account {utente.username}")
    s.commit()
    return utente, crea_token(utente)


def cambia_password(s: Session, utente: Utente, attuale: str, nuova: str) -> str:
    """L'utente sceglie la propria password. Restituisce un token nuovo: gli altri non valgono più (RF-AUT-05)."""
    if _prova(s, utente.username, attuale) is None:
        raise NonValido("la password attuale non è giusta")
    if attuale == nuova:
        raise NonValido("la nuova password è uguale a quella attuale")
    controlla_password(nuova, utente.username)
    _imposta_password(utente, nuova)
    audit.registra(s, utente, "CAMBIO_PASSWORD", f"account {utente.username}")
    s.commit()
    return crea_token(utente)


def reimposta_password(s: Session, amministratore: Utente, utente_id: uuid.UUID, nuova: str) -> Utente:
    """L'amministratore assegna una password a chi l'ha dimenticata; le sue sessioni aperte si chiudono."""
    utente = s.get(Utente, utente_id)
    if utente is None:
        raise NonTrovato("account non trovato")
    if utente.id == amministratore.id:
        raise Conflitto("per la propria password serve quella attuale: usare «Cambia password»")
    controlla_password(nuova, utente.username)
    _imposta_password(utente, nuova)
    tentativi.azzera(utente.username)
    audit.registra(s, amministratore, "NUOVA_PASSWORD", f"account {utente.username}")
    s.commit()
    return utente


def _imposta_password(utente: Utente, nuova: str) -> None:
    utente.password_hash, utente.password_cambiata_il = cifra(nuova), adesso().replace(microsecond=0)


def crea_token(utente: Utente) -> str:
    ora, i = adesso(), impostazioni()
    return jwt.encode(
        {"sub": str(utente.id), "ruolo": utente.ruolo, "iat": ora, "exp": ora + timedelta(minutes=i.jwt_durata_minuti)},
        i.jwt_segreto,
        _ALGORITMO,
    )


def utente_del_token(s: Session, token: str) -> Utente | None:
    """None se il token è scaduto o falso, o se l'account è stato disattivato nel frattempo."""
    try:
        dati = jwt.decode(token, impostazioni().jwt_segreto, [_ALGORITMO], options={"require": ["exp", "sub"]})
        utente = s.get(Utente, uuid.UUID(dati["sub"]))
    except (jwt.PyJWTError, ValueError):
        return None
    if utente is None or not utente.attivo:
        return None
    cambiata = utente.password_cambiata_il
    # Il token riporta i secondi interi: quello rilasciato insieme al cambio resta valido.
    return None if cambiata and dati.get("iat", 0) < int(cambiata.timestamp()) else utente


def elenco(s: Session) -> list[Utente]:
    return list(s.scalars(select(Utente).order_by(Utente.username)))


def crea(s: Session, amministratore: Utente, username: str, password: str, ruolo: Ruolo) -> Utente:
    controlla_password(password, username)
    utente = CLASSE_DEL_RUOLO[ruolo](username=username, password_hash=cifra(password))
    s.add(utente)
    audit.registra(s, amministratore, "CREAZIONE_ACCOUNT", f"account {username}", f"ruolo: {ruolo.value}")
    try:
        s.commit()  # il vincolo di unicità vale anche per due richieste simultanee
    except IntegrityError as e:
        s.rollback()
        raise Conflitto("esiste già un account con questo nome utente") from e
    return utente


def imposta_attivo(s: Session, amministratore: Utente, utente_id: uuid.UUID, attivo: bool) -> Utente:
    utente = s.get(Utente, utente_id)
    if utente is None:
        raise NonTrovato("account non trovato")
    if utente.id == amministratore.id:
        raise Conflitto("non si può disattivare il proprio account")
    if utente.attivo != attivo:
        utente.attivo = attivo
        audit.registra(
            s,
            amministratore,
            "RIATTIVAZIONE_ACCOUNT" if attivo else "DISATTIVAZIONE_ACCOUNT",
            f"account {utente.username}",
        )
        s.commit()
    return utente

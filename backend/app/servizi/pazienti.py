"""Dati anagrafici di un paziente e sua registrazione da parte del medico o dell'amministratore (RF-PAZ-01)."""

from __future__ import annotations

import re
import uuid
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..persistenza.modelli import Paziente, Utente
from . import audit
from .errori import Conflitto, NonTrovato

# Le cifre possono essere sostituite da lettere quando due persone avrebbero lo stesso codice.
_CIFRA = "[0-9LMNPQRSTUV]"
_CODICE_FISCALE = re.compile(rf"[A-Z]{{6}}{_CIFRA}{{2}}[A-EHLMPRST]{_CIFRA}{{2}}[A-Z]{_CIFRA}{{3}}[A-Z]")
_NOME = re.compile(r"[^\W\d_]+(?:[ '’\-][^\W\d_]+)*'?")


_MESI = "ABCDEHLMPRST"
_CIFRE_SOSTITUITE = str.maketrans("LMNPQRSTUV", "0123456789")


def nascita_nel_codice(codice: str, nascita: date) -> bool:
    """Vero se anno, mese e giorno scritti nel codice fiscale sono quelli di nascita (il giorno è + 40 per le donne)."""
    anno, giorno = (int(codice[a:b].translate(_CIFRE_SOSTITUITE)) for a, b in ((6, 8), (9, 11)))
    return (anno, _MESI.index(codice[8]) + 1, giorno % 40) == (nascita.year % 100, nascita.month, nascita.day) and (
        giorno <= 71
    )


class NuovoPaziente(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    nome: str = Field(max_length=80)
    cognome: str = Field(max_length=80)
    codice_fiscale: str
    data_nascita: date

    @field_validator("nome", "cognome")
    @classmethod
    def _solo_lettere(cls, valore: str) -> str:
        valore = " ".join(valore.split())
        if not _NOME.fullmatch(valore):
            raise ValueError("usare solo lettere, spazi, apostrofi e trattini")
        return valore

    @field_validator("codice_fiscale")
    @classmethod
    def _formato(cls, valore: str) -> str:
        """Controlla la forma e non il carattere finale: i pazienti del prototipo hanno codici inventati."""
        valore = valore.upper()
        if not _CODICE_FISCALE.fullmatch(valore):
            raise ValueError("servono 16 caratteri nel formato RSSMRA58E14X000T")
        return valore

    @field_validator("data_nascita")
    @classmethod
    def _nel_passato(cls, valore: date) -> date:
        if not date(1900, 1, 1) <= valore <= audit.oggi():
            raise ValueError("la data deve essere compresa tra il 1900 e oggi")
        return valore

    @model_validator(mode="after")
    def _codice_e_nascita(self):
        """Una data sbagliata farebbe arrivare al servizio IA quella vera, non riconosciuta (RNF-PRI-02)."""
        if not nascita_nel_codice(self.codice_fiscale, self.data_nascita):
            nascita = f"{self.data_nascita:%d/%m/%Y}"
            raise ValueError(f"il codice fiscale non corrisponde alla data di nascita {nascita}: controllare entrambi")
        return self


def elenco(s: Session) -> list[Paziente]:
    in_elenco = select(Paziente).where(Paziente.eliminato_il.is_(None))
    return list(s.scalars(in_elenco.order_by(Paziente.cognome, Paziente.nome)))


def in_elenco(paziente: Paziente | None) -> Paziente:
    """Un paziente eliminato non si apre più, nemmeno dall'indirizzo dei suoi referti o della sua sintesi."""
    if paziente is None or paziente.eliminato_il is not None:
        raise NonTrovato("paziente non trovato")
    return paziente


def codice_occupato(s: Session, codice: str, diverso_da: uuid.UUID | None = None) -> str | None:
    altro = s.scalar(select(Paziente).where(Paziente.codice_fiscale == codice, Paziente.id != diverso_da))
    if altro is None:
        return None
    if altro.eliminato_il is not None:
        return "un paziente eliminato ha già questo codice fiscale: si può ripristinare"
    return "esiste già un paziente con questo codice fiscale"


def registra(s: Session, utente: Utente, dati: NuovoPaziente) -> Paziente:
    if motivo := codice_occupato(s, dati.codice_fiscale):
        raise Conflitto(motivo)
    paziente = Paziente(**dati.model_dump())
    s.add(paziente)
    audit.registra(s, utente, "CREAZIONE_PAZIENTE", f"paziente {dati.codice_fiscale}")
    try:
        s.commit()  # il vincolo di unicità vale anche per due richieste simultanee
    except IntegrityError as e:
        s.rollback()
        raise Conflitto("esiste già un paziente con questo codice fiscale") from e
    return paziente

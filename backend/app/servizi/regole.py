"""Regole di gravità: proposta, approvazione e versioni (RF-GRA-06, RF-GRA-07, RF-GRA-08)."""

from __future__ import annotations

import uuid
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..configurazione import configurazione
from ..dominio import gravita
from ..dominio.tipi import LivelloGravita, StatoReferto, StatoRegola
from ..persistenza.modelli import Paziente, Referto, RegolaGravita, Utente, ValoreLaboratorio
from . import audit, composizione
from .errori import Conflitto, NonTrovato, NonValido

Soglia = Decimal
_CONDIZIONE = ("unita", "sotto", "sopra", "variazione", "variazione_relativa", "entro_giorni")


def _it(n: Decimal) -> str:
    return f"{n:f}".replace(".", ",")


class PropostaRegola(BaseModel):
    """La condizione è fatta solo di soglie numeriche: una soglia non numerica è rifiutata dallo schema."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    codice: str = Field(pattern=r"^[A-Z0-9]+(-[A-Z0-9]+)+$", max_length=40)
    loinc: str
    unita: str
    livello: LivelloGravita
    sotto: Soglia | None = Field(default=None, ge=0, max_digits=12, decimal_places=4)
    sopra: Soglia | None = Field(default=None, ge=0, max_digits=12, decimal_places=4)
    variazione: Soglia | None = Field(default=None, gt=0, max_digits=12, decimal_places=4)
    variazione_relativa: bool | None = None
    entro_giorni: int | None = Field(default=None, ge=1, le=3650)
    fonte: str = Field(min_length=3, max_length=500)

    @model_validator(mode="after")
    def _condizione(self):
        soglie = self.sotto is not None or self.sopra is not None
        variazione = [self.variazione, self.variazione_relativa, self.entro_giorni]
        if self.livello == LivelloGravita.CRITICO:
            if not soglie or any(x is not None for x in variazione):
                raise ValueError("una regola critica ha solo le soglie «sotto» e/o «sopra»")
            if self.sotto is not None and self.sopra is not None and self.sotto >= self.sopra:
                raise ValueError("la soglia «sotto» deve essere minore di «sopra»")
        elif soglie or any(x is None for x in variazione):
            raise ValueError("una regola di variazione ha soglia, tipo (relativa o assoluta) e numero di giorni")
        return self


def elenco(s: Session) -> list[RegolaGravita]:
    regole = s.scalars(select(RegolaGravita)).all()
    return sorted(regole, key=lambda r: (r.codice, [-int(p) for p in r.versione.split(".")]))


def proponi(s: Session, responsabile: Utente, p: PropostaRegola) -> RegolaGravita:
    parametro = configurazione().dizionario.per_loinc.get(p.loinc)
    if parametro is None:
        raise NonValido("il parametro non è nel dizionario")
    if p.unita not in parametro.unita_ammesse:
        raise NonValido(f"unità non ammessa per {parametro.nome}: {', '.join(parametro.unita_ammesse)}")
    minimo, massimo = parametro.unita_ammesse[p.unita]
    for soglia in (p.sotto, p.sopra):
        if soglia is not None and not minimo <= soglia <= massimo:
            raise NonValido(
                f"la soglia {_it(soglia)} non è plausibile per {parametro.nome}: i valori vanno da "
                f"{_it(minimo)} a {_it(massimo)} {p.unita}. Controllare la virgola"
            )
    versioni = list(s.scalars(select(RegolaGravita).where(RegolaGravita.codice == p.codice).with_for_update()))
    if any(v.stato == StatoRegola.PROPOSTA for v in versioni):
        raise Conflitto("c'è già una versione proposta di questa regola in attesa di approvazione")
    if any(v.loinc != p.loinc or v.livello != p.livello for v in versioni):
        raise Conflitto("il codice è già usato per un altro parametro o per un altro livello")
    in_vigore = next(iter(gravita.regole_in_vigore(versioni)), None)
    if in_vigore is not None and all(getattr(in_vigore, c) == getattr(p, c) for c in _CONDIZIONE):
        raise Conflitto(f"la condizione è uguale a quella della versione {in_vigore.versione}, già in vigore")
    ultima = max((tuple(int(x) for x in v.versione.split(".")) for v in versioni), default=(1, -1))
    regola = RegolaGravita(
        **p.model_dump(),
        parametro=parametro.nome,
        versione=f"{ultima[0]}.{ultima[1] + 1}",
        stato=StatoRegola.PROPOSTA,
        proposta_da_id=responsabile.id,
    )
    s.add(regola)
    audit.registra(s, responsabile, "PROPOSTA_REGOLA", f"regola {regola.codice} v{regola.versione}")
    s.commit()
    return regola


def approva(s: Session, responsabile: Utente, regola_id: uuid.UUID) -> RegolaGravita:
    """La nuova versione vale per le sintesi composte da questo momento in poi."""
    regola = s.get(RegolaGravita, regola_id, with_for_update=True)
    if regola is None:
        raise NonTrovato("regola non trovata")
    if regola.stato == StatoRegola.APPROVATA:
        raise Conflitto("la regola è già approvata")
    regola.stato, regola.approvata_il, regola.approvata_da_id = StatoRegola.APPROVATA, audit.oggi(), responsabile.id
    audit.registra(s, responsabile, "APPROVAZIONE_REGOLA", f"regola {regola.codice} v{regola.versione}")
    s.commit()
    return regola


def impatto(s: Session, regola_id: uuid.UUID) -> dict:
    """Che cosa cambierebbe approvando la proposta, sui valori già in archivio (RF-GRA-09).

    Restituisce solo conteggi: il responsabile clinico non vede pazienti né referti (SR 2.1)."""
    proposta = s.get(RegolaGravita, regola_id)
    if proposta is None:
        raise NonTrovato("regola non trovata")
    if proposta.stato != StatoRegola.PROPOSTA:
        raise Conflitto("la regola è già approvata")
    oggi = [r for r in gravita.regole_in_vigore(s.scalars(select(RegolaGravita))) if r.codice == proposta.codice]
    valori = s.scalars(
        select(ValoreLaboratorio)
        .join(ValoreLaboratorio.referto)
        .join(Referto.paziente)
        .where(
            ValoreLaboratorio.loinc == proposta.loinc,
            Referto.stato == StatoReferto.COMPLETATA,
            Referto.escluso_il.is_(None),
            Paziente.eliminato_il.is_(None),
        )
        .options(selectinload(ValoreLaboratorio.verifiche), selectinload(ValoreLaboratorio.referto))
    ).all()
    per_paziente: dict[uuid.UUID, list] = {}
    for v in valori:
        per_paziente.setdefault(v.referto.paziente_id, []).append(v)
    conteggio = {"valori": 0, "oggi": 0, "con_la_proposta": 0, "in_piu": 0, "in_meno": 0}
    for gruppo in per_paziente.values():
        prima = composizione.applica_regole(gruppo, oggi, scrivi=False)
        dopo = composizione.applica_regole(gruppo, [proposta], scrivi=False)
        conteggio["valori"] += len(dopo)
        for v in dopo:
            a, b = bool(prima[v]), bool(dopo[v])
            conteggio["oggi"] += a
            conteggio["con_la_proposta"] += b
            conteggio["in_piu"] += b and not a
            conteggio["in_meno"] += a and not b
    return conteggio

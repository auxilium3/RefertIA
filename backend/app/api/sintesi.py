"""Revisione, conferma, scarto e copia della sintesi (RF-REV, RF-SIN). Solo per il medico."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, StringConstraints

from ..dominio.tipi import SezioneSintesi, StatoSintesi, TipoFrase
from ..persistenza.modelli import Sintesi
from ..servizi import discorsiva, revisione
from ..servizi.audit import ROMA
from ..servizi.errori import Conflitto, NonTrovato
from ..servizi.pazienti import in_elenco
from . import viste
from .dipendenze import MedicoCorrente, Sessione

router = APIRouter(tags=["sintesi e revisione"])
TITOLI = {
    SezioneSintesi.VALORI_CRITICI: "Valori critici",
    SezioneSintesi.VALORI_FUORI_INTERVALLO: "Valori fuori intervallo",
    SezioneSintesi.REPERTI_PRESENTI: "Reperti presenti",
    SezioneSintesi.REPERTI_ESCLUSI: "Reperti esclusi",
    SezioneSintesi.REPERTI_INCERTI: "Reperti incerti",
    SezioneSintesi.CONFRONTI: "Confronti con esami precedenti",
    SezioneSintesi.FOLLOW_UP: "Follow-up raccomandati",
}


class Scarto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    motivo: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


def _sintesi(s, sintesi_id: uuid.UUID) -> Sintesi:
    x = s.get(Sintesi, sintesi_id)
    if x is None:
        raise NonTrovato("sintesi non trovata")
    in_elenco(x.paziente)
    return x


@router.post("/sintesi/{sintesi_id}/coda/apertura")
def apri_coda(sintesi_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Apre la coda: la sintesi passa a In verifica (RF-REV-01)."""
    return coda(revisione.apri_coda(s, sintesi_id).id, s, _)


@router.get("/sintesi/{sintesi_id}/coda")
def coda(sintesi_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Elementi ordinati per classe di priorità (RF-REV-02)."""
    x = _sintesi(s, sintesi_id)
    prima = revisione.decisioni_precedenti(s, x)
    return viste.intestazione_sintesi(x) | {
        "paziente": viste.paziente(x.paziente),
        "elementi": [viste.elemento(e, prima.get(e.dato_id or e.frase_id or e.referto_id)) for e in x.coda],
    }


@router.patch("/elementi/{elemento_id}")
def decidi(elemento_id: uuid.UUID, richiesta: revisione.RichiestaDecisione, s: Sessione, medico: MedicoCorrente):
    """Una decisione su un solo elemento. Non esiste un endpoint per decidere più elementi insieme (RF-REV-05)."""
    return viste.elemento(revisione.decidi(s, medico, elemento_id, richiesta))


@router.post("/sintesi/{sintesi_id}/conferma")
def conferma(sintesi_id: uuid.UUID, s: Sessione, medico: MedicoCorrente):
    """409 con l'elenco degli elementi senza decisione, o se la sintesi non è In verifica."""
    return viste.intestazione_sintesi(revisione.conferma(s, medico, sintesi_id))


@router.post("/sintesi/{sintesi_id}/scarta")
def scarta(sintesi_id: uuid.UUID, dati: Scarto, s: Sessione, medico: MedicoCorrente):
    return viste.intestazione_sintesi(revisione.scarta(s, medico, sintesi_id, dati.motivo))


@router.post("/sintesi/{sintesi_id}/discorsiva")
def genera_discorsiva(sintesi_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    return viste.discorsiva(discorsiva.genera(s, sintesi_id))


@router.get("/sintesi/{sintesi_id}/testo")
def testo(sintesi_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Testo da copiare nel diario clinico, solo se la sintesi è Verificata (RF-SIN-05)."""
    x = _sintesi(s, sintesi_id)
    if x.stato != StatoSintesi.VERIFICATA:
        raise Conflitto("si può copiare solo una sintesi Verificata", stato=x.stato)
    p = x.paziente
    parti = [
        f"Sintesi dei referti di {p.nome} {p.cognome}, verificata da {x.verificata_da.username} "
        f"il {x.verificata_il.astimezone(ROMA):%d/%m/%Y alle %H:%M}"
    ]
    for sezione, titolo in TITOLI.items():
        righe = [r.testo for r in x.righe if r.tipo == TipoFrase.RIGA_STRUTTURATA and r.sezione == sezione]
        if righe:
            parti.append("\n".join([titolo.upper(), *(f"- {r}" for r in righe)]))
    return {"testo": "\n\n".join(parti)}

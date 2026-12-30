"""Revisione del medico: coda, decisioni, conferma e scarto (RF-REV)."""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..configurazione import configurazione
from ..dominio import gravita
from ..dominio.composizione import numero_it
from ..dominio.stati import TransizioneNonAmmessa, stato_di
from ..dominio.tipi import (
    Certezza,
    Decisione,
    EsitoConfronto,
    OrigineDato,
    Polarita,
    StatoDato,
    StatoSintesi,
    TipoReferto,
)
from ..persistenza.modelli import ElementoRevisione, Frase, Referto, Reperto, Sintesi, Utente, ValoreLaboratorio, adesso
from . import audit, composizione
from .elaborazione import archivio, tabella_originale
from .errori import Conflitto, NonTrovato, NonValido
from .pazienti import in_elenco


class DatiRepertoMedico(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    entita: str = Field(min_length=1, max_length=500)
    sede: str | None = Field(default=None, max_length=500)
    polarita: Polarita
    certezza: Certezza
    confronto: EsitoConfronto | None = None
    data_confronto: date | None = None
    follow_up: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _confronto(self):
        if self.data_confronto and self.confronto is None:
            raise ValueError("la data dell'esame precedente serve solo se c'è un confronto")
        return self


class DatiValoreMedico(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    parametro: str = Field(min_length=1, max_length=200)
    operatore: str | None = Field(default=None, pattern="^(<|<=|>|>=)$")
    valore: Decimal = Field(ge=0, max_digits=12, decimal_places=4)
    unita: str = Field(min_length=1, max_length=40)
    range_min: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=4)
    range_max: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=4)
    riga: int | None = Field(default=None, ge=1)  # riga di origine, solo per un valore aggiunto

    @model_validator(mode="after")
    def _intervallo(self):
        if self.range_min is not None and self.range_max is not None and self.range_min >= self.range_max:
            raise ValueError("il minimo dell'intervallo deve essere più basso del massimo")
        return self


class RichiestaDecisione(BaseModel):
    """Corpo di PATCH /elementi/{id}: una decisione su un solo elemento (RF-REV-05)."""

    model_config = ConfigDict(extra="forbid")
    decisione: Decisione
    fonte_aperta: bool
    durata_sec: int = Field(ge=0, le=86400)
    reperto: DatiRepertoMedico | None = None
    valore: DatiValoreMedico | None = None

    @model_validator(mode="after")
    def _dati_solo_se_corregge(self):
        presenti = (self.reperto is not None) + (self.valore is not None)
        if self.decisione == Decisione.CORREGGO and presenti != 1:
            raise ValueError("con «correggo» serve il dato corretto o quello da aggiungere")
        if self.decisione != Decisione.CORREGGO and presenti:
            raise ValueError("il dato si invia solo con «correggo»")
        return self


# ------------------------------------------------------------------ sintesi
def sintesi_bloccata(s: Session, sintesi_id: uuid.UUID) -> Sintesi:
    """SELECT ... FOR UPDATE: decisioni, conferma e scarto della stessa sintesi avvengono una alla volta."""
    sintesi = s.scalar(select(Sintesi).where(Sintesi.id == sintesi_id).with_for_update())
    if sintesi is None:
        raise NonTrovato("sintesi non trovata")
    in_elenco(sintesi.paziente)
    return sintesi


def _oggetto(sintesi: Sintesi) -> str:
    return f"sintesi {sintesi.id} del paziente {sintesi.paziente.codice_fiscale}"


def apri_coda(s: Session, sintesi_id: uuid.UUID) -> Sintesi:
    sintesi = sintesi_bloccata(s, sintesi_id)
    _transizione(sintesi, lambda stato: stato.apri_coda())
    s.commit()
    return sintesi


def _transizione(sintesi: Sintesi, operazione, **dettagli) -> None:
    try:
        sintesi.stato = operazione(stato_di(sintesi.stato))
    except TransizioneNonAmmessa as e:
        raise Conflitto(str(e), stato=sintesi.stato, **dettagli) from e


def conferma(s: Session, medico: Utente, sintesi_id: uuid.UUID) -> Sintesi:
    """Operazione atomica (RNF-AFF-03): di due conferme simultanee la seconda trova lo stato già cambiato."""
    sintesi = sintesi_bloccata(s, sintesi_id)
    mancanti = [e for e in sintesi.coda if e.decisione is None]
    _transizione(
        sintesi,
        lambda stato: stato.conferma(len(mancanti)),
        elementi_mancanti=[{"id": str(e.id), "motivo": e.motivo} for e in mancanti],
    )
    sintesi.verificata_il, sintesi.verificata_da_id = adesso(), medico.id
    audit.registra(s, medico, "CONFERMA_SINTESI", _oggetto(sintesi))
    s.commit()
    return sintesi


def scarta(s: Session, medico: Utente, sintesi_id: uuid.UUID, motivo: str) -> Sintesi:
    sintesi = sintesi_bloccata(s, sintesi_id)
    _transizione(sintesi, lambda stato: stato.scarta())
    sintesi.motivo_scarto = motivo
    audit.registra(s, medico, "SCARTO_SINTESI", _oggetto(sintesi), f"motivo: {motivo}")
    s.commit()
    return sintesi


# ------------------------------------------------------------------ decisioni
def decidi(s: Session, medico: Utente, elemento_id: uuid.UUID, richiesta: RichiestaDecisione) -> ElementoRevisione:
    trovato = s.get(ElementoRevisione, elemento_id)
    if trovato is None:
        raise NonTrovato("elemento non trovato")
    sintesi = sintesi_bloccata(s, trovato.sintesi_id)
    s.refresh(trovato)
    e = trovato
    if sintesi.stato != StatoSintesi.IN_VERIFICA:
        raise Conflitto("si può decidere solo quando la sintesi è In verifica", stato=sintesi.stato)
    _annulla_precedente(s, e)
    if richiesta.decisione == Decisione.CORREGGO:
        nuovo = _correggi(s, e, richiesta) if e.dato is not None else _aggiungi(s, e, richiesta)
        s.add(nuovo)
        s.flush()
        e.dato_medico = nuovo
    e.decisione, e.deciso_il, e.deciso_da_id = richiesta.decisione, adesso(), medico.id
    e.fonte_aperta, e.durata_sec = richiesta.fonte_aperta, richiesta.durata_sec
    frase = e.frase or getattr(e.dato, "frase", None)
    if frase is not None:
        s.flush()
        reperti = list(s.scalars(select(Reperto).where(Reperto.frase_id == frase.id)))
        confermati = {x.dato_id for x in sintesi.coda if x.dato_id and x.decisione == Decisione.CONFERMO}
        composizione.aggiorna_copertura(frase, reperti, configurazione(), confermati)
        if e.dato is not None:
            composizione.aggiorna_domanda(sintesi, frase)
    fonte = "aperta" if e.fonte_aperta else "non aperta"
    audit.registra(
        s,
        medico,
        "DECISIONE",
        f"elemento {e.id}: {descrivi(e)}",
        f"decisione: {e.decisione.value}; fonte {fonte}; durata: {e.durata_sec} s",
    )
    composizione.ricomponi(s, sintesi)
    s.commit()
    return e


def decisioni_precedenti(s: Session, sintesi: Sintesi) -> dict[uuid.UUID, ElementoRevisione]:
    """Per ogni dato, frase o referto della coda, l'ultima decisione presa in una sintesi anteriore (RF-REV-10).

    Un nuovo referto rende obsoleta la sintesi e la coda riparte da zero. Le decisioni restano esplicite
    (RF-REV-04), ma il medico vede che cosa era già stato deciso e da chi."""
    e = ElementoRevisione
    vecchi = s.scalars(
        select(e)
        .join(e.sintesi)
        .where(Sintesi.paziente_id == sintesi.paziente_id, Sintesi.id != sintesi.id, e.decisione.is_not(None))
        .order_by(e.deciso_il)
    )
    return {x.dato_id or x.frase_id or x.referto_id: x for x in vecchi}


def descrivi(e: ElementoRevisione) -> str:
    if e.dato is not None:
        nome = e.dato.entita if isinstance(e.dato, Reperto) else e.dato.parametro
        return f"{nome} ({e.dato.referto.nome_file})"
    if e.frase is not None:
        return f"frase {e.frase.numero} ({e.frase.referto.nome_file})"
    return e.referto.nome_file


def _annulla_precedente(s: Session, e: ElementoRevisione) -> None:
    """Il medico può cambiare idea finché la sintesi è In verifica; il registro conserva entrambe le decisioni."""
    if e.dato_medico is None:
        return
    vecchio, e.dato_medico = e.dato_medico, None
    sintesi = e.sintesi
    for riga in list(sintesi.righe):  # le righe si riscrivono subito dopo
        sintesi.righe.remove(riga)
    s.flush()
    originale, vecchio.corregge = vecchio.corregge, None
    s.delete(vecchio)
    s.flush()
    if originale is not None:
        originale.stato = StatoDato.VERIFICATO
        composizione.aggiorna_stato(originale)


def _correggi(s: Session, e: ElementoRevisione, richiesta: RichiestaDecisione):
    """RF-REV-06: la correzione è un nuovo dato con origine MEDICO; l'originale resta consultabile."""
    originale = e.dato
    if isinstance(originale, Reperto):
        if richiesta.reperto is None:
            raise NonValido("l'elemento riguarda un reperto")
        nuovo = _reperto(originale.frase, richiesta.reperto)
    else:
        if richiesta.valore is None:
            raise NonValido("l'elemento riguarda un valore di laboratorio")
        nuovo = _valore(originale.referto, richiesta.valore, originale.riga, originale.pagina, originale.flag_lab)
    originale.stato = StatoDato.SOSTITUITO
    nuovo.corregge = originale
    return nuovo


def _aggiungi(s: Session, e: ElementoRevisione, richiesta: RichiestaDecisione):
    """RF-REV-07: dato non estratto, collegato alla frase o alla riga da cui proviene."""
    if e.frase is not None:
        if richiesta.reperto is None:
            raise NonValido("l'elemento riguarda una frase: serve un reperto")
        return _reperto(e.frase, richiesta.reperto)
    if e.referto.tipo != TipoReferto.LABORATORIO or e.referto.data_esame is None:
        raise NonValido(
            "a questo referto non si possono aggiungere dati: confermare la presa visione o segnarlo non pertinente"
        )
    if richiesta.valore is None or richiesta.valore.riga is None:
        raise NonValido("serve un valore di laboratorio con la riga di origine")
    _riga_libera(s, e.referto, richiesta.valore.riga)
    return _valore(e.referto, richiesta.valore, richiesta.valore.riga, None, None)


def _riga_libera(s: Session, referto: Referto, riga: int) -> None:
    """Un valore si aggiunge solo a una riga che esiste nella tabella e che non è già stata letta."""
    contenuto = archivio().leggi(referto.percorso, referto.sha256)
    righe = {n for n, _, _ in tabella_originale(referto, contenuto).celle} if contenuto else set()
    lette = set(s.scalars(select(ValoreLaboratorio.riga).where(ValoreLaboratorio.referto_id == referto.id)))
    if riga not in righe:
        raise NonValido(f"la riga {riga} non esiste: la tabella del referto ha {len(righe)} righe")
    if riga in lette:
        raise NonValido(f"la riga {riga} è già stata letta: scegliere una delle righe mancanti")


def _reperto(frase: Frase, d: DatiRepertoMedico) -> Reperto:
    if d.data_confronto and frase.referto.data_esame and d.data_confronto >= frase.referto.data_esame:
        raise NonValido("l'esame di confronto deve essere precedente alla data del referto")
    return Reperto(
        referto_id=frase.referto_id,
        frase=frase,
        origine=OrigineDato.MEDICO,
        stato=StatoDato.VERIFICATO,
        citazione=frase.testo,
        inizio=frase.inizio,
        fine=frase.fine,
        entita=d.entita,
        sede=d.sede or None,
        polarita=d.polarita,
        certezza=d.certezza,
        confronto=d.confronto,
        data_confronto=d.data_confronto,
        follow_up=d.follow_up or None,
    )


def _valore(
    referto: Referto, d: DatiValoreMedico, riga: int, pagina: int | None, flag: str | None
) -> ValoreLaboratorio:
    dizionario = configurazione().dizionario
    parametro = dizionario.trova(d.parametro)
    unita = dizionario.normalizza_unita(d.unita)
    if parametro is not None:  # anche chi corregge può dimenticare una virgola
        if unita not in parametro.unita_ammesse:
            ammesse = ", ".join(parametro.unita_ammesse)
            raise NonValido(f"unità «{d.unita}» non prevista per {parametro.nome}: usare {ammesse}")
        minimo, massimo = parametro.unita_ammesse[unita]
        if not minimo <= d.valore <= massimo:
            scritto = f"{numero_it(d.valore)} {unita}"
            raise NonValido(f"{scritto} non è plausibile per {parametro.nome}: controllare la virgola")
    nuovo = ValoreLaboratorio(
        referto_id=referto.id,
        origine=OrigineDato.MEDICO,
        stato=StatoDato.VERIFICATO,
        riga=riga,
        pagina=pagina,
        parametro=d.parametro,
        loinc=parametro.loinc if parametro else None,
        operatore=d.operatore,
        valore=d.valore,
        unita=unita,
        range_min=d.range_min,
        range_max=d.range_max,
        flag_lab=flag,
    )
    nuovo.fuori_intervallo = gravita.posizione_nell_intervallo(nuovo) in ("H", "L")
    return nuovo

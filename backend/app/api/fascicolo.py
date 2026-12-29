"""Pazienti, referti, elaborazioni e consultazione (RF-IMP, RF-CON). Solo per il medico."""

from __future__ import annotations

import uuid
from datetime import date
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, Response, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import distinct_on

from ..configurazione import configurazione
from ..dominio.laboratorio import FormatoNonRiconosciuto, decodifica
from ..dominio.scadenze import scadenza
from ..dominio.tipi import (
    Formato,
    SezioneSintesi,
    StatoCopertura,
    StatoDato,
    StatoReferto,
    StatoSintesi,
    TipoFrase,
    TipoReferto,
)
from ..impostazioni import impostazioni
from ..persistenza.modelli import (
    DatoEstratto,
    ElaborazioneLLM,
    ElementoRevisione,
    FraseSintesi,
    Paziente,
    Referto,
    Reperto,
    Sintesi,
    ValoreLaboratorio,
)
from ..servizi import importazione
from ..servizi.elaborazione import elabora, tabella_originale
from ..servizi.errori import NonTrovato
from ..servizi.pazienti import in_elenco
from . import viste
from .dipendenze import MedicoCorrente, Sessione

router = APIRouter(tags=["fascicolo"])


def _paziente(s, paziente_id: uuid.UUID) -> Paziente:
    return in_elenco(s.get(Paziente, paziente_id))


def _ultima_sintesi(s, paziente_id: uuid.UUID) -> Sintesi | None:
    return s.scalar(
        select(Sintesi)
        .where(Sintesi.paziente_id == paziente_id, Sintesi.stato != StatoSintesi.OBSOLETA)
        .order_by(Sintesi.creata_il.desc())
        .limit(1)
    )


@router.get("/pazienti")
def elenco(s: Sessione, _: MedicoCorrente):
    """Pazienti con lo stato della sintesi e quanto resta da fare. Poche query, qualunque sia il numero di pazienti."""
    referti = dict(
        s.execute(
            select(Referto.paziente_id, func.count()).where(Referto.escluso_il.is_(None)).group_by(Referto.paziente_id)
        ).all()
    )
    ultime = {
        x.paziente_id: x
        for x in s.scalars(
            select(Sintesi)
            .where(Sintesi.stato != StatoSintesi.OBSOLETA)
            .order_by(Sintesi.paziente_id, Sintesi.creata_il.desc())
            .ext(distinct_on(Sintesi.paziente_id))
        )
    }
    identificativi = [x.id for x in ultime.values()]
    critici = dict(
        s.execute(
            select(FraseSintesi.sintesi_id, func.count())
            .where(FraseSintesi.sintesi_id.in_(identificativi), FraseSintesi.sezione == SezioneSintesi.VALORI_CRITICI)
            .group_by(FraseSintesi.sintesi_id)
        ).all()
    )
    da_decidere = dict(
        s.execute(
            select(ElementoRevisione.sintesi_id, func.count())
            .where(ElementoRevisione.sintesi_id.in_(identificativi), ElementoRevisione.decisione.is_(None))
            .group_by(ElementoRevisione.sintesi_id)
        ).all()
    )
    risposta = []
    for p in s.scalars(
        select(Paziente).where(Paziente.eliminato_il.is_(None)).order_by(Paziente.cognome, Paziente.nome)
    ):
        x = ultime.get(p.id)
        risposta.append(
            viste.paziente(p)
            | {
                "referti": referti.get(p.id, 0),
                "stato_sintesi": x.stato if x else None,
                "critici": critici.get(x.id, 0) if x else 0,
                "da_decidere": da_decidere.get(x.id, 0) if x else 0,
            }
        )
    return risposta


@router.get("/pazienti/{paziente_id}")
def vista(paziente_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Referti con tipo, data e stato, e stato della sintesi corrente (RF-CON-01)."""
    p, sintesi = _paziente(s, paziente_id), _ultima_sintesi(s, paziente_id)
    referti = s.scalars(
        select(Referto)
        .where(Referto.paziente_id == p.id)
        .order_by(Referto.data_esame.desc().nulls_first(), Referto.nome_file)
    )
    return viste.paziente(p) | {
        "referti": [viste.referto(r) for r in referti],
        "sintesi": viste.intestazione_sintesi(sintesi) if sintesi else None,
    }


@router.post("/pazienti/{paziente_id}/referti", status_code=status.HTTP_202_ACCEPTED)
def importa(
    paziente_id: uuid.UUID,
    s: Sessione,
    medico: MedicoCorrente,
    lavori: BackgroundTasks,
    file: list[UploadFile] = File(...),
):
    """Importa uno o più file e avvia l'elaborazione. L'id dell'elaborazione è quello della nuova sintesi."""
    # Si legge al massimo un byte oltre il limite: basta per rifiutare un file troppo grande senza tenerlo in memoria.
    limite = impostazioni().dimensione_massima_mb * 1024 * 1024 + 1
    contenuti = [(f.filename or "senza nome", f.file.read(limite)) for f in file]
    sintesi, accettati, rifiutati = importazione.importa(s, medico, paziente_id, contenuti)
    if sintesi is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, {"messaggio": "nessun file importato", "rifiutati": rifiutati}
        )
    lavori.add_task(elabora, sintesi.id)
    return {"elaborazione_id": sintesi.id, "accettati": [viste.referto(r) for r in accettati], "rifiutati": rifiutati}


@router.post("/pazienti/{paziente_id}/elaborazione", status_code=status.HTTP_202_ACCEPTED)
def rielabora(paziente_id: uuid.UUID, s: Sessione, medico: MedicoCorrente, lavori: BackgroundTasks):
    """Nuovo tentativo dopo un errore di elaborazione o dopo lo scarto della sintesi."""
    sintesi = importazione.rielabora(s, medico, paziente_id)
    lavori.add_task(elabora, sintesi.id)
    return {"elaborazione_id": sintesi.id}


class Esclusione(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    motivo: str = Field(min_length=3, max_length=500)


@router.post("/pazienti/{paziente_id}/referti/{referto_id}/esclusione", status_code=status.HTTP_202_ACCEPTED)
def escludi(
    paziente_id: uuid.UUID,
    referto_id: uuid.UUID,
    dati: Esclusione,
    s: Sessione,
    medico: MedicoCorrente,
    lavori: BackgroundTasks,
):
    """Toglie un referto dal fascicolo senza cancellare il file (RF-IMP-06)."""
    return _ricomponi(importazione.escludi(s, medico, paziente_id, referto_id, dati.motivo), lavori)


@router.post("/pazienti/{paziente_id}/referti/{referto_id}/ripristino", status_code=status.HTTP_202_ACCEPTED)
def ripristina(
    paziente_id: uuid.UUID, referto_id: uuid.UUID, s: Sessione, medico: MedicoCorrente, lavori: BackgroundTasks
):
    return _ricomponi(importazione.ripristina(s, medico, paziente_id, referto_id), lavori)


class DataEsame(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    data_esame: date
    esame: str | None = Field(default=None, max_length=200)


@router.post("/pazienti/{paziente_id}/referti/{referto_id}/data-esame", status_code=status.HTTP_202_ACCEPTED)
def scrivi_data(
    paziente_id: uuid.UUID,
    referto_id: uuid.UUID,
    dati: DataEsame,
    s: Sessione,
    medico: MedicoCorrente,
    lavori: BackgroundTasks,
):
    """La data che il file non riporta, scritta dal medico (RF-IMP-08)."""
    sintesi = importazione.scrivi_data(s, medico, paziente_id, referto_id, dati.data_esame, dati.esame or None)
    return _ricomponi(sintesi, lavori)


def _ricomponi(sintesi: Sintesi | None, lavori: BackgroundTasks) -> dict:
    if sintesi is not None:
        lavori.add_task(elabora, sintesi.id)
    return {"elaborazione_id": sintesi.id if sintesi else None}


@router.get("/elaborazioni/{elaborazione_id}")
def avanzamento(elaborazione_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    sintesi = s.get(Sintesi, elaborazione_id)
    if sintesi is None:
        raise NonTrovato("elaborazione non trovata")
    in_elenco(sintesi.paziente)
    stati = list(
        s.scalars(select(Referto.stato).where(Referto.paziente_id == sintesi.paziente_id, Referto.escluso_il.is_(None)))
    )
    return {
        "id": sintesi.id,
        "in_corso": sintesi.stato == StatoSintesi.IN_ELABORAZIONE,
        "stato_sintesi": sintesi.stato,
        "referti_totali": len(stati),
        "referti_pronti": sum(x != StatoReferto.IN_CORSO for x in stati),
    }


@router.get("/pazienti/{paziente_id}/sintesi")
def sintesi_corrente(paziente_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Ultima sintesi con le sezioni nell'ordine di RF-SIN-02 e, se richiesta, la versione discorsiva."""
    _paziente(s, paziente_id)
    x = _ultima_sintesi(s, paziente_id)
    if x is None:
        raise NonTrovato("il paziente non ha ancora una sintesi")
    return viste.intestazione_sintesi(x) | {
        "righe": [viste.riga(r) for r in x.righe if r.tipo == TipoFrase.RIGA_STRUTTURATA],
        "discorsiva": viste.discorsiva(x),
        "modelli": {
            "estrazione": sorted(
                s.scalars(
                    select(ElaborazioneLLM.modello)
                    .join(Referto, Referto.id == ElaborazioneLLM.referto_id)
                    .where(Referto.paziente_id == paziente_id, Referto.escluso_il.is_(None))
                    .distinct()
                )
            ),
            "discorsiva": s.scalar(
                select(ElaborazioneLLM.modello)
                .where(ElaborazioneLLM.sintesi_id == x.id)
                .order_by(ElaborazioneLLM.creata_il.desc())
                .limit(1)
            ),
        },
    }


@router.get("/referti/{referto_id}")
def apri(referto_id: uuid.UUID, s: Sessione, medico: MedicoCorrente, lavori: BackgroundTasks):
    """Referto originale dopo il controllo dell'impronta, con frasi e copertura oppure righe della tabella."""
    r, contenuto, da_elaborare = importazione.apri_originale(s, medico, referto_id)
    if da_elaborare:
        lavori.add_task(elabora, da_elaborare)
    risposta = viste.referto(r) | {
        "alterato": contenuto is None,
        "testo": None,
        "frasi": [],
        "conteggio": {},
        "tabella": None,
        "intestazione": None,
    }
    if contenuto is None:
        return risposta
    if r.tipo == TipoReferto.IMAGING:
        completata = r.stato == StatoReferto.COMPLETATA
        frasi = [viste.frase(f) for f in r.frasi] if completata else []
        conteggio = {c: sum(f["copertura"] == c for f in frasi) for c in StatoCopertura} if completata else {}
        return risposta | {"testo": r.testo_estratto, "frasi": frasi, "conteggio": conteggio}
    try:
        t = tabella_originale(r, contenuto)
        righe = [{"riga": n, "pagina": pagina, "celle": celle} for n, pagina, celle in t.celle]
        m = t.metadati  # chi è il paziente secondo il file: serve quando c'è un dubbio (RF-IMP-07)
        scritto = {"paziente": m.paziente, "codice_fiscale": m.codice_fiscale, "data_nascita": m.data_nascita}
        return risposta | {"tabella": {"intestazioni": t.intestazioni, "righe": righe}, "intestazione": scritto}
    except FormatoNonRiconosciuto:  # non interpretato, ma sempre consultabile (RF-LAB-03)
        return risposta | {"testo": None if r.formato == Formato.PDF else decodifica(contenuto)}


@router.get("/referti/{referto_id}/originale")
def scarica(referto_id: uuid.UUID, s: Sessione, medico: MedicoCorrente):
    """Il file caricato, identico byte per byte."""
    r, contenuto, _ = importazione.apri_originale(s, medico, referto_id)
    if contenuto is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "il referto è alterato: l'impronta non coincide con quella registrata"
        )
    tipi = {Formato.PDF: "application/pdf", Formato.FHIR: "application/json"}
    return Response(
        contenuto,
        media_type=tipi.get(r.formato, "text/plain; charset=utf-8"),
        headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(r.nome_file)}"},
    )


@router.get("/dati/{dato_id}")
def dettaglio(dato_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Origine, verifiche e regole di un dato, con la versione corretta o quella originale (RF-CON-03, RF-REV-06)."""
    d = s.get(DatoEstratto, dato_id)
    if d is None:
        raise NonTrovato("dato non trovato")
    in_elenco(d.referto.paziente)
    correzione = s.scalar(select(DatoEstratto).where(DatoEstratto.corregge_id == d.id))
    return viste.dato(d) | {
        "originale": viste.dato(d.corregge) if d.corregge else None,
        "correzione": viste.dato(correzione) if correzione else None,
    }


def _attivi(classe, paziente_id):
    return (
        select(classe)
        .join(classe.referto)
        .where(
            Referto.paziente_id == paziente_id,
            Referto.stato == StatoReferto.COMPLETATA,
            Referto.escluso_il.is_(None),
            classe.stato != StatoDato.SOSTITUITO,
        )
    )


@router.get("/pazienti/{paziente_id}/parametri")
def parametri(paziente_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Parametri di laboratorio disponibili per l'andamento, con le misure in ordine di data."""
    _paziente(s, paziente_id)
    noti = configurazione().dizionario.per_loinc
    per_codice: dict[str, list[ValoreLaboratorio]] = {}
    for v in s.scalars(
        _attivi(ValoreLaboratorio, paziente_id)
        .where(ValoreLaboratorio.loinc.is_not(None))
        .order_by(Referto.data_esame, Referto.data_firma, ValoreLaboratorio.riga)
    ):
        per_codice.setdefault(v.loinc, []).append(v)
    return [
        {
            "loinc": c,
            "nome": noti[c].nome,
            "misure": len(valori),
            "ultimo": viste.dato(valori[-1]),
            "serie": [f"{v.valore:f}" for v in valori if v.unita == valori[-1].unita],
        }
        for c, valori in sorted(per_codice.items(), key=lambda x: noti[x[0]].nome)
        if c in noti
    ]


@router.get("/pazienti/{paziente_id}/andamento")
def andamento(paziente_id: uuid.UUID, loinc: str, s: Sessione, _: MedicoCorrente):
    """Valori di un parametro in ordine cronologico (RF-CON-04)."""
    _paziente(s, paziente_id)
    parametro = configurazione().dizionario.per_loinc.get(loinc)
    if parametro is None:
        raise NonTrovato("parametro non presente nel dizionario")
    valori = s.scalars(
        _attivi(ValoreLaboratorio, paziente_id)
        .where(ValoreLaboratorio.loinc == loinc)
        .order_by(Referto.data_esame, Referto.data_firma, ValoreLaboratorio.riga)
    )
    return {"loinc": loinc, "nome": parametro.nome, "valori": [viste.dato(v) for v in valori]}


@router.get("/pazienti/{paziente_id}/follow-up")
def follow_up(paziente_id: uuid.UUID, s: Sessione, _: MedicoCorrente):
    """Follow-up raccomandati con la frase di origine, la data prevista e l'eventuale esame successivo (RF-CON-05)."""
    _paziente(s, paziente_id)
    reperti = s.scalars(
        _attivi(Reperto, paziente_id)
        .where(Reperto.follow_up.is_not(None))
        .order_by(Referto.data_esame.desc(), Reperto.inizio)
    ).all()
    esami = s.scalars(
        select(Referto).where(
            Referto.paziente_id == paziente_id,
            Referto.tipo == TipoReferto.IMAGING,
            Referto.stato == StatoReferto.COMPLETATA,
            Referto.escluso_il.is_(None),
        )
    ).all()
    risposta = []
    for r in reperti:
        controllo = f"{r.follow_up} {r.entita}"
        successivo = configurazione().confronti.successivo(controllo, r.referto, esami)
        risposta.append(
            viste.dato(r)
            | {
                "scadenza": scadenza(r.follow_up, r.referto.data_esame),
                "esame_successivo": successivo
                and {"id": successivo.id, "esame": successivo.esame, "data_esame": successivo.data_esame},
            }
        )
    return risposta

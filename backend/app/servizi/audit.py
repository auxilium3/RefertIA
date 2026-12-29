"""Registro di audit (RF-AUD). La voce si aggiunge nella stessa transazione dell'azione che descrive."""

from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from ..dominio.tipi import Decisione
from ..persistenza.modelli import ElementoRevisione, Utente, VoceAudit

ROMA = ZoneInfo("Europe/Rome")
AZIONI = (
    "ACCESSO",
    "ACCESSO_RIFIUTATO",
    "CAMBIO_PASSWORD",
    "CREAZIONE_PAZIENTE",
    "MODIFICA_PAZIENTE",
    "ELIMINAZIONE_PAZIENTE",
    "RIPRISTINO_PAZIENTE",
    "IMPORT",
    "ESCLUSIONE_REFERTO",
    "RIPRISTINO_REFERTO",
    "DATA_REFERTO",
    "RIELABORAZIONE",
    "DECISIONE",
    "CONFERMA_SINTESI",
    "SCARTO_SINTESI",
    "REFERTO_ALTERATO",
    "PROPOSTA_REGOLA",
    "APPROVAZIONE_REGOLA",
    "CREAZIONE_ACCOUNT",
    "DISATTIVAZIONE_ACCOUNT",
    "RIATTIVAZIONE_ACCOUNT",
    "NUOVA_PASSWORD",
)


def oggi() -> date:
    return datetime.now(ROMA).date()


def registra(s: Session, utente: Utente, azione: str, oggetto: str, dettagli: str | None = None) -> None:
    assert azione in AZIONI
    s.add(VoceAudit(utente_id=utente.id, azione=azione, oggetto=oggetto, dettagli=dettagli))


def _periodo(colonna, dal: date | None, al: date | None) -> list:
    """I giorni si intendono nel fuso orario italiano, estremi compresi."""
    condizioni = []
    if dal:
        condizioni.append(colonna >= datetime.combine(dal, time.min, ROMA))
    if al:
        condizioni.append(colonna <= datetime.combine(al, time.max, ROMA))
    return condizioni


def cerca(
    s: Session, utente: str | None, dal: date | None, al: date | None, azione: str | None, pagina: int, quante: int
) -> tuple[int, list[VoceAudit]]:
    condizioni = _periodo(VoceAudit.istante, dal, al)
    if azione:
        condizioni.append(VoceAudit.azione == azione)
    if utente:
        condizioni.append(VoceAudit.autore.has(Utente.username == utente))
    totale = s.scalar(select(func.count()).select_from(VoceAudit).where(*condizioni))
    voci = s.scalars(
        select(VoceAudit)
        .where(*condizioni)
        .options(joinedload(VoceAudit.autore))
        .order_by(VoceAudit.istante.desc(), VoceAudit.id)
        .offset(pagina * quante)
        .limit(quante)
    ).all()
    return totale, list(voci)


def indicatori(s: Session, dal: date | None, al: date | None) -> dict:
    """RF-AUD-04: quota senza fonte aperta, durata mediana, quota di correzioni."""
    e = ElementoRevisione
    totale, senza_fonte, correzioni, mediana = s.execute(
        select(
            func.count(),
            func.count().filter(e.fonte_aperta.is_(False)),
            func.count().filter(e.decisione == Decisione.CORREGGO),
            func.percentile_cont(0.5).within_group(e.durata_sec),
        ).where(e.decisione.is_not(None), *_periodo(e.deciso_il, dal, al))
    ).one()
    return {
        "decisioni": totale,
        "senza_fonte": senza_fonte,
        "correzioni": correzioni,
        "quota_senza_fonte": senza_fonte / totale if totale else None,
        "durata_mediana_sec": float(mediana) if mediana is not None else None,
        "quota_correzioni": correzioni / totale if totale else None,
    }

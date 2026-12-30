"""Sintesi discorsiva facoltativa, accettata frase per frase (RF-SIN-07, RF-SIN-08)."""

from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from ..adattatori.servizio_ia import RispostaNonValida, ServizioNonDisponibile, servizio_ia
from ..configurazione import configurazione
from ..dominio.discorsiva import DatoCitabile, dati_omessi
from ..dominio.tipi import (
    Decisione,
    EsitoConfronto,
    EsitoVerifica,
    SezioneSintesi,
    StatoDato,
    StatoSintesi,
    TipoFrase,
)
from ..persistenza.modelli import ElaborazioneLLM, FraseSintesi, Sintesi
from .composizione import Fascicolo
from .errori import Conflitto, NonTrovato, ServizioEsterno
from .pazienti import in_elenco
from .revisione import sintesi_bloccata

_DA_NON_OMETTERE = (SezioneSintesi.VALORI_CRITICI, SezioneSintesi.FOLLOW_UP)
OMESSO = "omesso"  # riga aggiunta dal sistema perché il testo non riporta un dato importante


def _citabili(s: Session, sintesi: Sintesi) -> dict[str, DatoCitabile]:
    decisi = {e.dato_id for e in sintesi.coda if e.decisione == Decisione.CONFERMO}
    per_dato: dict = {}
    for riga in sintesi.righe:
        if riga.tipo == TipoFrase.RIGA_STRUTTURATA:
            for dato in riga.dati:
                per_dato.setdefault(dato.id, (dato, []))[1].append(riga)
    # Andamento dei valori: confronto con la misura precedente dello stesso parametro.
    andamento, precedenti = {}, {}
    valori = [v for v in Fascicolo(s, sintesi.paziente_id).valori if v.stato != StatoDato.SOSTITUITO and v.loinc]
    for v in sorted(valori, key=lambda v: (v.referto.data_esame, v.riga)):
        prima = precedenti.get(v.loinc)
        if prima is not None and prima.unita == v.unita:
            andamento[v.id] = (
                EsitoConfronto.AUMENTATO
                if v.valore > prima.valore
                else EsitoConfronto.RIDOTTO
                if v.valore < prima.valore
                else EsitoConfronto.INVARIATO
            )
        precedenti[v.loinc] = v
    citabili = {}
    for i, (dato, righe) in enumerate(per_dato.values(), 1):
        citabili[f"D{i}"] = DatoCitabile(
            f"D{i}",
            [r.testo for r in righe],
            dato,
            verificato=dato.stato == StatoDato.VERIFICATO or dato.id in decisi,
            andamento=andamento.get(dato.id),
            critico=any(r.sezione == SezioneSintesi.VALORI_CRITICI for r in righe),
            follow_up=next((dato.follow_up for r in righe if r.sezione == SezioneSintesi.FOLLOW_UP), None),
            importanti=tuple(r.testo for r in righe if r.sezione in _DA_NON_OMETTERE),
        )
    return citabili


def _richiesta(s: Session, sintesi: Sintesi) -> tuple[dict[str, DatoCitabile], str]:
    if sintesi.stato not in (StatoSintesi.DA_VERIFICARE, StatoSintesi.IN_VERIFICA, StatoSintesi.VERIFICATA):
        raise Conflitto("la sintesi discorsiva si può richiedere solo per la sintesi corrente", stato=sintesi.stato)
    citabili = _citabili(s, sintesi)
    if not citabili:
        raise Conflitto("la sintesi non contiene dati da riformulare")
    # Ogni dato si invia una volta, con la sua riga principale: RNF-PRI-03, solo i dati necessari.
    return citabili, "\n".join(f"[{c}] {' / '.join(d.righe)}" for c, d in citabili.items())


def _scrivi(s: Session, sintesi_id: uuid.UUID, dati: str):
    """Interroga il servizio IA, con una sola ripetizione. Ogni risposta resta registrata (RNF-SEC-07)."""
    ia = servizio_ia()
    try:
        try:
            return ia.scrivi_sintesi(dati)
        except RispostaNonValida as prima:
            _registra(s, sintesi_id, prima.chiamata)
            s.commit()
            return ia.scrivi_sintesi(dati)
    except RispostaNonValida as seconda:
        _registra(s, sintesi_id, seconda.chiamata)
        s.commit()
        raise ServizioEsterno(
            "il servizio IA ha restituito due risposte non valide: resta la sintesi strutturata"
        ) from seconda
    except ServizioNonDisponibile as e:
        raise ServizioEsterno(f"il servizio IA non è disponibile ({e}): resta la sintesi strutturata") from e


def genera(s: Session, sintesi_id: uuid.UUID) -> Sintesi:
    sintesi = s.get(Sintesi, sintesi_id)
    if sintesi is None:
        raise NonTrovato("sintesi non trovata")
    in_elenco(sintesi.paziente)
    _, dati = _richiesta(s, sintesi)
    # La risposta può richiedere un minuto: nel frattempo la sintesi resta libera per le decisioni del medico.
    s.commit()
    testo, chiamata = _scrivi(s, sintesi_id, dati)
    s.expire_all()
    sintesi = sintesi_bloccata(s, sintesi_id)
    _registra(s, sintesi_id, chiamata)
    citabili, adesso = _richiesta(s, sintesi)
    if adesso != dati:
        s.commit()
        raise Conflitto("mentre l'IA scriveva la sintesi è cambiata: generare di nuovo il testo")

    for riga in [r for r in sintesi.righe if r.tipo == TipoFrase.FRASE_DISCORSIVA]:
        sintesi.righe.remove(riga)
    s.flush()
    ordine = 1000

    def aggiungi(frase: str, esito: EsitoVerifica, dati_citati: list, falliti: str | None = None) -> None:
        nonlocal ordine
        ordine += 1
        sintesi.righe.append(
            FraseSintesi(
                ordine=ordine,
                tipo=TipoFrase.FRASE_DISCORSIVA,
                testo=frase,
                esito_controlli=esito,
                controlli_falliti=falliti,
                dati=dati_citati,
            )
        )

    accettate, sostituite = [], set()
    controllo = configurazione().discorsiva
    for frase in testo.frasi:
        citati = [citabili[c] for c in dict.fromkeys(frase.dati)]
        falliti = controllo.controlla(frase.testo, citati)
        if not falliti:
            accettate.append((frase.testo, citati))
            aggiungi(frase.testo, EsitoVerifica.SUPERATA, [d.dato for d in citati])
            continue
        for d in citati:  # al posto della frase scartata compare la riga strutturata
            for riga in d.righe:
                if riga not in sostituite:
                    sostituite.add(riga)
                    aggiungi(riga, EsitoVerifica.FALLITA, [d.dato], ", ".join(falliti))
    for d in dati_omessi(list(citabili.values()), accettate):
        for riga in d.importanti:
            if riga not in sostituite:
                aggiungi(riga, EsitoVerifica.FALLITA, [d.dato], OMESSO)
    s.commit()
    return sintesi


def _registra(s: Session, sintesi_id: uuid.UUID, c) -> None:
    s.add(
        ElaborazioneLLM(
            sintesi_id=sintesi_id,
            modello=c.modello,
            versione_prompt=c.versione_prompt,
            richiesta=c.richiesta,
            risposta=c.risposta,
        )
    )

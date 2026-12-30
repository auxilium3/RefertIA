"""Costruisce sintesi e coda di un paziente dai dati estratti, sul fascicolo completo.

Regole di gravità, confronto tra esami e copertura si calcolano qui, dopo la lettura di tutti i referti:
la misura precedente o l'esame di confronto possono arrivare con lo stesso import, o con uno successivo."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from itertools import groupby

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..configurazione import Configurazione
from ..dominio import coda as dom_coda, composizione as dom, doppioni, gravita, verifiche
from ..dominio.tipi import (
    Decisione,
    EsitoControllo,
    EsitoVerifica,
    FraseReferto,
    OrigineDato,
    StatoDato,
    StatoReferto,
    TipoFrase,
    TipoReferto,
    TipoVerifica,
)
from ..persistenza.modelli import (
    ElementoRevisione,
    Frase,
    FraseSintesi,
    Paziente,
    Referto,
    RegolaGravita,
    Reperto,
    Sintesi,
    ValoreLaboratorio,
    Verifica,
)


class Fascicolo:
    """Referti e dati di un paziente, caricati in una volta sola."""

    def __init__(self, s: Session, paziente_id):
        self.referti = list(
            s.scalars(
                select(Referto)
                .where(Referto.paziente_id == paziente_id, Referto.escluso_il.is_(None))
                .options(selectinload(Referto.frasi))
                .order_by(Referto.data_esame, Referto.id)
            )
        )
        validi = [r.id for r in self.referti if r.stato == StatoReferto.COMPLETATA]
        self.valori = list(
            s.scalars(
                select(ValoreLaboratorio)
                .where(ValoreLaboratorio.referto_id.in_(validi))
                .options(
                    selectinload(ValoreLaboratorio.verifiche),
                    selectinload(ValoreLaboratorio.regole),
                    selectinload(ValoreLaboratorio.referto),
                )
            )
        )
        self.reperti = list(
            s.scalars(
                select(Reperto)
                .where(Reperto.referto_id.in_(validi))
                .options(selectinload(Reperto.verifiche), selectinload(Reperto.frase), selectinload(Reperto.referto))
            )
        )
        self.frasi = [f for r in self.referti if r.id in set(validi) for f in r.frasi]


def frase_dominio(f: Frase) -> FraseReferto:
    return FraseReferto(f.numero, f.inizio, f.fine, f.sezione, f.testo)


def imposta_verifica(dato, controllo: EsitoControllo) -> None:
    voce = next((v for v in dato.verifiche if v.tipo == controllo.tipo), None)
    if voce is None:
        voce = Verifica(tipo=controllo.tipo)
        dato.verifiche.append(voce)
    voce.esito, voce.dettaglio = controllo.esito, controllo.dettaglio


def aggiorna_stato(dato) -> None:
    if dato.stato != StatoDato.SOSTITUITO:
        superate = all(v.esito == EsitoVerifica.SUPERATA for v in dato.verifiche)
        dato.stato = StatoDato.VERIFICATO if superate else StatoDato.CON_SEGNALAZIONI


# ------------------------------------------------------------------ passaggi
def classifica_valori(s: Session, fascicolo: Fascicolo) -> tuple[str, set]:
    """Applica le regole in vigore. Restituisce le versioni usate e i valori con unità diversa dalla regola."""
    regole = gravita.regole_in_vigore(s.scalars(select(RegolaGravita)))
    return ", ".join(f"{r.codice} v{r.versione}" for r in regole), applica_regole(fascicolo.valori, regole)


def applica_regole(valori: list[ValoreLaboratorio], regole: list, scrivi: bool = True) -> set | dict:
    """Classifica i valori di un paziente in ordine di data.

    Con scrivi=False non tocca i valori e restituisce le regole di ciascuno: serve a provare una regola
    prima di approvarla (RF-GRA-09)."""
    unita_diverse, esiti, precedenti = set(), {}, defaultdict(list)

    def ordine(v):
        return v.referto.data_esame, v.referto.data_firma or datetime.min, str(v.referto_id), v.riga

    attivi = sorted((v for v in valori if v.stato != StatoDato.SOSTITUITO), key=ordine)
    for _, gruppo in groupby(attivi, key=lambda v: v.referto_id):
        classificati = []
        for v in gruppo:
            # Un parametro sconosciuto o un valore non plausibile non si classifica: è già in coda.
            falliti = {c.tipo for c in v.verifiche if c.esito == EsitoVerifica.FALLITA}
            if falliti & {TipoVerifica.L2, TipoVerifica.L3}:
                esito = gravita.Classificazione([], False, None)
            else:
                esito = gravita.classifica(v, v.referto.data_esame, precedenti[v.loinc], regole)
                classificati.append(v)
            esiti[v.id] = esito.regole
            if scrivi:
                v.regole, v.riferimento = esito.regole, esito.riferimento
            if esito.unita_diversa:
                unita_diverse.add(v.id)
        for v in classificati:  # un valore si confronta con i referti precedenti, non con il proprio
            precedenti[v.loinc].append((v, v.referto.data_esame))
    return unita_diverse if scrivi else esiti


def collega_confronti(fascicolo: Fascicolo, conf: Configurazione) -> None:
    """V2 completa: entità nella frase ed esame di confronto nel fascicolo (RF-VER-02, RF-VER-03)."""
    esami = [r for r in fascicolo.referti if r.tipo == TipoReferto.IMAGING and r.stato == StatoReferto.COMPLETATA]
    for r in fascicolo.reperti:
        if r.data_confronto:
            altri = [x for x in esami if x.id != r.referto_id]
            r.referto_confronto = conf.confronti.trova(r.data_confronto, r.frase.testo, altri)
        if r.origine == OrigineDato.MEDICO:
            continue
        controllo = verifiche.verifica_attribuzione(r, frase_dominio(r.frase), conf.lessico)
        if controllo.esito == EsitoVerifica.SUPERATA and r.data_confronto and r.referto_confronto is None:
            controllo = EsitoControllo(TipoVerifica.V2, EsitoVerifica.FALLITA, dom.MANCA_CONFRONTO)
        imposta_verifica(r, controllo)
        aggiorna_stato(r)


def aggiorna_copertura(
    frase: Frase, reperti: list[Reperto], conf: Configurazione, confermati: set = frozenset()
) -> None:
    """reperti: tutti quelli che citano la frase. Contano solo quelli non sostituiti e con citazione valida,
    oppure confermati dal medico."""
    validi = [r for r in reperti if r.stato != StatoDato.SOSTITUITO and (r.id in confermati or not dom.bloccato(r))]
    frase.copertura, frase.dettaglio_copertura = conf.copertura.stato(frase.testo, frase.sezione, validi, frase.motivo)


def avvisi_sui_referti(s: Session, fascicolo: Fascicolo) -> dict:
    """Referti che ripetono il contenuto di un altro o che si trovano anche presso un altro paziente (RF-IMP-07)."""
    letti = [r for r in fascicolo.referti if r.stato == StatoReferto.COMPLETATA]
    dal_file = [v for v in fascicolo.valori if v.origine != OrigineDato.MEDICO]
    avvisi = defaultdict(list)
    for referto_id, originale in doppioni.copie(letti, dal_file, fascicolo.frasi).items():
        avvisi[referto_id].append(f"ha lo stesso contenuto di «{originale.nome_file}»: può essere un doppione")
    altrove = set(
        s.scalars(
            select(Referto.sha256)
            .join(Referto.paziente)
            .where(
                Paziente.eliminato_il.is_(None),
                Referto.sha256.in_([r.sha256 for r in letti]),
                Referto.paziente_id.not_in({r.paziente_id for r in letti}),
                Referto.escluso_il.is_(None),
            )
        )
    )
    for r in letti:
        if r.sha256 in altrove:
            avvisi[r.id].append("lo stesso file è anche nel fascicolo di un altro paziente")
    return avvisi


def scrivi_righe(s: Session, sintesi: Sintesi, fascicolo: Fascicolo) -> None:
    """Riscrive le righe della sintesi strutturata tenendo conto delle decisioni già prese."""
    decisi = {e.dato_id for e in sintesi.coda if e.dato_id and e.decisione in (Decisione.CONFERMO, Decisione.CORREGGO)}
    esclusi = {e.dato_id for e in sintesi.coda if e.dato_id and e.decisione == Decisione.NON_PERTINENTE}
    sintesi.righe.clear()
    s.flush()
    for i, riga in enumerate(dom.componi(fascicolo.valori, fascicolo.reperti, decisi, esclusi), 1):
        sintesi.righe.append(
            FraseSintesi(
                ordine=i, tipo=TipoFrase.RIGA_STRUTTURATA, sezione=riga.sezione, testo=riga.testo, dati=riga.dati
            )
        )


def componi(s: Session, sintesi: Sintesi, conf: Configurazione) -> bool:
    """Compone sintesi e coda di una sintesi nuova. Falso se nessun referto è elaborabile."""
    fascicolo = Fascicolo(s, sintesi.paziente_id)
    sintesi.versioni_regole, unita_diverse = classifica_valori(s, fascicolo)
    collega_confronti(fascicolo, conf)
    per_frase: dict = {}
    for r in fascicolo.reperti:
        per_frase.setdefault(r.frase_id, []).append(r)
    for f in fascicolo.frasi:
        aggiorna_copertura(f, per_frase.get(f.id, []), conf)
    elementi = dom_coda.costruisci_coda(
        fascicolo.valori,
        fascicolo.reperti,
        fascicolo.frasi,
        fascicolo.referti,
        unita_diverse,
        avvisi_sui_referti(s, fascicolo),
    )
    sintesi.coda.clear()
    for i, e in enumerate(elementi, 1):
        sintesi.coda.append(
            ElementoRevisione(
                ordine=i, priorita=e.priorita, motivo=e.motivo, dato=e.dato, frase=e.frase, referto=e.referto
            )
        )
    scrivi_righe(s, sintesi, fascicolo)
    return any(r.stato == StatoReferto.COMPLETATA for r in fascicolo.referti)


def ricomponi(s: Session, sintesi: Sintesi) -> None:
    """Dopo una decisione: aggiorna classificazione e righe, senza toccare la coda."""
    s.flush()
    s.expire(sintesi, ["coda", "righe"])
    fascicolo = Fascicolo(s, sintesi.paziente_id)
    classifica_valori(s, fascicolo)
    scrivi_righe(s, sintesi, fascicolo)


def aggiorna_domanda(sintesi: Sintesi, frase: Frase) -> None:
    """Dopo una decisione su un dato: se la sua frase ora è coperta non c'è più nulla da chiedere su di lei.
    Se il medico cambia idea e la frase torna scoperta, la domanda ricompare."""
    domanda = next((e for e in sintesi.coda if e.frase_id == frase.id), None)
    da_chiedere = dom_coda.costruisci_coda([], [], [frase], [], set())
    if domanda is None and da_chiedere:
        (nuova,) = da_chiedere
        ultimo = max((e.ordine for e in sintesi.coda), default=0)
        sintesi.coda.append(
            ElementoRevisione(ordine=ultimo + 1, priorita=nuova.priorita, motivo=nuova.motivo, frase=frase)
        )
    elif domanda is not None and not da_chiedere and domanda.decisione is None:
        sintesi.coda.remove(domanda)
    elif domanda is not None and da_chiedere:
        domanda.motivo = da_chiedere[0].motivo
    for i, e in enumerate(sorted(sintesi.coda, key=lambda e: (e.priorita, e.ordine)), 1):
        e.ordine = i


def escludi_referto(s: Session, sintesi: Sintesi, referto: Referto) -> None:
    """Referto alterato durante la revisione (RF-IMP-04): i suoi dati escono dalla sintesi e in coda
    compare un elemento di classe 2. Le decisioni già prese restano."""
    for e in list(sintesi.coda):
        origine = e.referto_id or (e.frase or e.dato).referto_id
        if origine == referto.id and e.decisione is None:
            sintesi.coda.remove(e)
    nuovo = next(iter(dom_coda.costruisci_coda([], [], [], [referto], set())))
    sintesi.coda.append(ElementoRevisione(ordine=0, priorita=nuovo.priorita, motivo=nuovo.motivo, referto=referto))
    for i, e in enumerate(sorted(sintesi.coda, key=lambda e: (e.priorita, e.ordine)), 1):
        e.ordine = i
    ricomponi(s, sintesi)

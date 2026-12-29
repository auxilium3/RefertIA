"""Elaborazione in background dei referti di un paziente (UML, messaggi 7-17).

Ogni referto usa la propria transazione e salva subito il risultato: un errore su un referto non blocca
gli altri e non fa perdere i dati già letti (RNF-AFF-01, RNF-AFF-02)."""

from __future__ import annotations

import logging
import threading
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adattatori.archivio import Archivio
from ..adattatori.servizio_ia import (
    Chiamata,
    Estrazione,
    RispostaNonValida,
    ServizioNonDisponibile,
    posizione_citazione,
    servizio_ia,
)
from ..configurazione import Configurazione, configurazione
from ..dominio import gravita, verifiche
from ..dominio.identita import controlla_identita, data_dell_esame
from ..dominio.laboratorio import FormatoNonRiconosciuto, decodifica, leggi_pagine
from ..dominio.pseudonimi import pseudonimizza
from ..dominio.stati import stato_di
from ..dominio.tipi import (
    Certezza,
    EsitoConfronto,
    Formato,
    Metadati,
    MotivoNonClinica,
    OrigineDato,
    Polarita,
    StatoReferto,
    StatoSintesi,
    TabellaLaboratorio,
    TipoReferto,
)
from ..impostazioni import impostazioni
from ..persistenza.base import fabbrica_sessioni
from ..persistenza.modelli import ElaborazioneLLM, Frase, Paziente, Referto, Reperto, Sintesi, ValoreLaboratorio
from . import composizione
from .audit import oggi

log = logging.getLogger("refertia.elaborazione")
_blocchi: dict[uuid.UUID, threading.Lock] = defaultdict(threading.Lock)
# Un referto lungo si invia a gruppi di frasi: una risposta troppo lunga verrebbe interrotta e scartata.
FRASI_PER_RICHIESTA = 30


class NonInterpretato(Exception):
    """Il referto resta consultabile ma non se ne estraggono dati."""


def archivio() -> Archivio:
    return Archivio(impostazioni().cartella_archivio)


def tabella_originale(referto: Referto, contenuto: bytes) -> TabellaLaboratorio:
    parser = configurazione().parser
    lettori = {Formato.CSV: parser.leggi_csv, Formato.FHIR: parser.leggi_fhir, Formato.PDF: parser.leggi_pdf}
    return lettori[referto.formato](contenuto)


# ------------------------------------------------------------------ job
def elabora(sintesi_id: uuid.UUID) -> None:
    """Elabora i referti in attesa del paziente, poi compone la sintesi. Un solo job per paziente alla volta."""
    with fabbrica_sessioni()() as s:
        paziente_id = s.get_one(Sintesi, sintesi_id).paziente_id
    with _blocchi[paziente_id]:
        with fabbrica_sessioni()() as s:
            in_attesa = list(
                s.scalars(
                    select(Referto.id).where(Referto.paziente_id == paziente_id, Referto.stato == StatoReferto.IN_CORSO)
                )
            )
        with ThreadPoolExecutor(max_workers=impostazioni().ia_richieste_parallele) as gruppo:
            list(gruppo.map(_elabora_referto, in_attesa))
        with fabbrica_sessioni().begin() as s:
            sintesi = s.get_one(Sintesi, sintesi_id, with_for_update=True)
            if sintesi.stato != StatoSintesi.IN_ELABORAZIONE:
                return  # un nuovo import l'ha resa obsoleta: comporrà il job successivo
            _ricontrolla_impronte(s, paziente_id)
            elaborabile = composizione.componi(s, sintesi, configurazione())
            sintesi.stato = stato_di(sintesi.stato).completa(elaborabile)


def riprendi_interrotte() -> None:
    """All'avvio: completa le elaborazioni interrotte da un arresto del server."""
    with fabbrica_sessioni()() as s:
        aperte = list(s.scalars(select(Sintesi.id).where(Sintesi.stato == StatoSintesi.IN_ELABORAZIONE)))
    for sintesi_id in aperte:
        threading.Thread(target=elabora, args=(sintesi_id,), daemon=True).start()


def _ricontrolla_impronte(s: Session, paziente_id: uuid.UUID) -> None:
    """I dati di un referto alterato non entrano nella sintesi, anche se era già stato letto (RF-IMP-04)."""
    for r in s.scalars(
        select(Referto).where(Referto.paziente_id == paziente_id, Referto.stato != StatoReferto.ALTERATO)
    ):
        if archivio().leggi(r.percorso, r.sha256) is None:
            r.stato, r.dettaglio_stato = StatoReferto.ALTERATO, None
    s.flush()


def _elabora_referto(referto_id: uuid.UUID) -> None:
    stato, dettaglio = StatoReferto.COMPLETATA, None
    try:
        with fabbrica_sessioni()() as s:
            r = s.get_one(Referto, referto_id)
            contenuto = archivio().leggi(r.percorso, r.sha256)
            if contenuto is None:
                r.stato = StatoReferto.ALTERATO
                s.commit()
                return
            dettaglio = _leggi(s, r, contenuto, configurazione())
            s.commit()
            tipo = r.tipo
        if tipo == TipoReferto.IMAGING:
            _estrai(referto_id)
    except (NonInterpretato, FormatoNonRiconosciuto) as e:
        stato, dettaglio = StatoReferto.NON_INTERPRETATO, str(e)
    except ServizioNonDisponibile as e:
        stato, dettaglio = StatoReferto.ERRORE, f"il servizio IA non è disponibile ({e})"
    except RispostaNonValida:
        stato, dettaglio = StatoReferto.ERRORE, "il servizio IA ha restituito due risposte non valide"
    except Exception as e:  # noqa: BLE001 - un errore imprevisto non deve fermare gli altri referti
        # Solo il tipo di errore: il messaggio potrebbe contenere il testo del referto (RNF-PRI-04).
        log.error("referto %s: errore imprevisto %s", referto_id, type(e).__name__)
        stato, dettaglio = StatoReferto.ERRORE, "errore interno durante la lettura del referto"
    with fabbrica_sessioni().begin() as s:
        r = s.get_one(Referto, referto_id)
        r.stato, r.dettaglio_stato = stato, dettaglio


# ------------------------------------------------------------------ lettura del file
def _leggi(s: Session, r: Referto, contenuto: bytes, conf: Configurazione) -> str | None:
    r.frasi.clear()
    if r.formato in (Formato.CSV, Formato.FHIR):
        r.tipo = TipoReferto.LABORATORIO
        s.commit()  # il tipo resta noto anche se il formato non viene riconosciuto
        return _leggi_laboratorio(s, r, tabella_originale(r, contenuto), conf)
    testo = decodifica(contenuto) if r.formato == Formato.TXT else leggi_pagine(contenuto)[0]
    if not testo.strip():
        scansione = ": è probabilmente una scansione, serve il PDF con il testo" if r.formato == Formato.PDF else ""
        raise NonInterpretato(f"il file non contiene testo{scansione}")
    if r.formato == Formato.PDF:
        try:
            return _leggi_laboratorio(s, r, tabella_originale(r, contenuto), conf)
        except FormatoNonRiconosciuto:
            if not any(
                f.sezione for f in conf.lettore.leggi(testo)[2]
            ):  # né tabella nota né sezioni di un referto di imaging
                raise
    metadati, estratto, frasi = conf.lettore.leggi(testo)
    r.tipo, r.testo_estratto = TipoReferto.IMAGING, estratto
    avvisi = _scrivi_metadati(s, r, metadati)
    if not frasi:
        raise NonInterpretato("il referto non contiene frasi")
    for f in frasi:
        r.frasi.append(Frase(numero=f.numero, inizio=f.inizio, fine=f.fine, sezione=f.sezione))
    return "; ".join(avvisi) or None


def _scrivi_metadati(s: Session, r: Referto, m: Metadati) -> list[str]:
    """Salva l'intestazione e controlla che il referto sia del paziente. Restituisce gli avvisi (RF-IMP-07)."""
    data, avviso = data_dell_esame(m)
    if m.data_esame is None and r.data_esame not in (None, data):  # l'ha scritta il medico (RF-IMP-08)
        data, avviso = r.data_esame, None
    m.data_esame = data
    for campo in ("esame", "autore", "laboratorio"):  # ciò che è già registrato non cambia con una nuova lettura
        setattr(r, campo, getattr(r, campo) or (getattr(m, campo) or "")[:200] or None)
    r.data_esame, r.data_firma = r.data_esame or m.data_esame, r.data_firma or m.data_firma
    p = s.get_one(Paziente, r.paziente_id)
    s.commit()  # anche un referto non interpretato mostra ciò che si è letto dell'intestazione
    motivo, avvisi = controlla_identita(m, p.nome, p.cognome, p.codice_fiscale, p.data_nascita, oggi())
    if motivo:
        raise NonInterpretato(motivo)
    return [*([avviso] if avviso else []), *avvisi]


def identita_del_file(r: Referto, paziente) -> tuple[str | None, list[str]] | None:
    """Ripete il confronto tra un referto già importato e i dati di un paziente, senza rileggere il contenuto
    clinico. paziente: qualunque oggetto con nome, cognome, codice fiscale e data di nascita. None se il file
    non si può leggere."""
    contenuto, conf = archivio().leggi(r.percorso, r.sha256), configurazione()
    if contenuto is None:
        return None
    try:
        if r.tipo == TipoReferto.LABORATORIO:
            m = tabella_originale(r, contenuto).metadati
        else:
            testo = decodifica(contenuto) if r.formato == Formato.TXT else leggi_pagine(contenuto)[0]
            m = conf.lettore.leggi(testo)[0]
    except FormatoNonRiconosciuto:
        return None
    m.data_esame = r.data_esame or data_dell_esame(m)[0]
    return controlla_identita(
        m, paziente.nome, paziente.cognome, paziente.codice_fiscale, paziente.data_nascita, oggi()
    )


def _leggi_laboratorio(s: Session, r: Referto, t: TabellaLaboratorio, conf: Configurazione) -> str | None:
    r.tipo = TipoReferto.LABORATORIO
    avvisi = _scrivi_metadati(s, r, t.metadati)
    if not t.celle:
        raise NonInterpretato("la tabella non contiene nessun risultato")
    for v in t.valori:
        dato = ValoreLaboratorio(
            referto_id=r.id,
            origine=OrigineDato.PARSER,
            pagina=v.pagina,
            riga=v.riga,
            parametro=v.parametro,
            loinc=v.loinc,
            operatore=v.operatore,
            valore=v.valore,
            unita=v.unita,
            range_min=v.range_min,
            range_max=v.range_max,
            flag_lab=v.flag_lab,
            fuori_intervallo=gravita.posizione_nell_intervallo(v) in ("H", "L"),
        )
        for controllo in gravita.controlli_laboratorio(v, t.metadati.laboratorio, conf.dizionario, conf.intervalli):
            composizione.imposta_verifica(dato, controllo)
        composizione.aggiorna_stato(dato)
        s.add(dato)
    if saltate := t.righe_non_lette:
        elenco = ", ".join(map(str, saltate[:12])) + (f" e altre {len(saltate) - 12}" if len(saltate) > 12 else "")
        quali = "la riga" if len(saltate) == 1 else "le righe"
        letti = f"{len(t.valori)} {'valore' if len(t.valori) == 1 else 'valori'}"
        righe = f"{len(t.celle)} {'riga' if len(t.celle) == 1 else 'righe'}"
        avvisi.insert(
            0, f"{'letto' if len(t.valori) == 1 else 'letti'} {letti} su {righe}: controllare {quali} {elenco}"
        )
    return "; ".join(avvisi) or None


# ------------------------------------------------------------------ estrazione con il servizio IA
def _salva_chiamata(referto_id: uuid.UUID, c: Chiamata) -> None:
    with fabbrica_sessioni().begin() as s:
        s.add(
            ElaborazioneLLM(
                referto_id=referto_id,
                modello=c.modello,
                versione_prompt=c.versione_prompt,
                richiesta=c.richiesta,
                risposta=c.risposta,
            )
        )


def _chiedi_reperti(referto_id: uuid.UUID, richiesta: str) -> Estrazione:
    try:
        estrazione, chiamata = servizio_ia().estrai_reperti(richiesta)
    except RispostaNonValida as prima:
        _salva_chiamata(referto_id, prima.chiamata)
        try:  # una sola ripetizione (RF-EST-05)
            estrazione, chiamata = servizio_ia().estrai_reperti(richiesta)
        except RispostaNonValida as seconda:
            _salva_chiamata(referto_id, seconda.chiamata)
            raise
    _salva_chiamata(referto_id, chiamata)
    return estrazione


def _estrai(referto_id: uuid.UUID) -> None:
    with fabbrica_sessioni()() as s:
        r = s.get_one(Referto, referto_id)
        p = r.paziente
        inviate = {
            f.numero: pseudonimizza(f.testo, p.nome, p.cognome, p.codice_fiscale, p.data_nascita) for f in r.frasi
        }
        righe = [(f.numero, f.sezione, inviate[f.numero]) for f in r.frasi]
    gruppi = [righe[i : i + FRASI_PER_RICHIESTA] for i in range(0, len(righe), FRASI_PER_RICHIESTA)]
    estrazioni = [_chiedi_reperti(referto_id, servizio_ia().prepara_testo(g)) for g in gruppi]

    conf = configurazione()
    with fabbrica_sessioni().begin() as s:
        r = s.get_one(Referto, referto_id)
        frasi = {f.numero: f for f in r.frasi}
        for x in (x for e in estrazioni for x in e.frasi_non_cliniche):
            frasi[x.frase].motivo = MotivoNonClinica(x.motivo)
        for x in (x for e in estrazioni for x in e.reperti):
            f = frasi[x.frase]
            a, b = posizione_citazione(x.citazione, inviate[x.frase])
            dato = Reperto(
                referto_id=r.id,
                frase=f,
                origine=OrigineDato.SERVIZIO_IA,
                inizio=f.inizio + a,
                fine=f.inizio + b,
                # se la citazione è valida si riporta il testo originale, senza segnaposto
                citazione=f.testo[a:b] if b else x.citazione,
                entita=x.entita.strip(),
                sede=x.sede or None,
                polarita=Polarita(x.polarita),
                certezza=Certezza(x.certezza),
                confronto=EsitoConfronto(x.confronto) if x.confronto else None,
                data_confronto=x.data_confronto,
                follow_up=x.follow_up or None,
            )
            frase = composizione.frase_dominio(f)
            composizione.imposta_verifica(dato, verifiche.verifica_esistenza(dato, r.testo_estratto, frase))
            composizione.imposta_verifica(dato, verifiche.verifica_attribuzione(dato, frase, conf.lessico))
            v3, atteso = verifiche.verifica_interpretazione(dato, frase, conf.analizzatore)
            if v3:
                composizione.imposta_verifica(dato, v3)
                dato.analizzatore = {
                    "polarita": atteso.polarita,
                    "certezza": atteso.certezza,
                    "confronto": atteso.confronto,
                    "espressione": atteso.espressione,
                }
            composizione.aggiorna_stato(dato)
            s.add(dato)

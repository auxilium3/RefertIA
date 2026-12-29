"""Trasforma gli oggetti del database nel JSON che riceve la dashboard."""

from __future__ import annotations

from ..configurazione import configurazione
from ..dominio.composizione import bloccato
from ..dominio.tipi import EsitoVerifica, TipoFrase
from ..persistenza.modelli import (
    DatoEstratto,
    ElementoRevisione,
    Frase,
    FraseSintesi,
    Paziente,
    Referto,
    RegolaGravita,
    Reperto,
    Sintesi,
    VoceAudit,
)
from ..servizi.importazione import senza_data


def _numero(x) -> str | None:
    """I decimali viaggiano come testo, per non perdere precisione né zeri finali."""
    return None if x is None else f"{x:f}"


def paziente(p: Paziente) -> dict:
    return {
        "id": p.id,
        "nome": p.nome,
        "cognome": p.cognome,
        "codice_fiscale": p.codice_fiscale,
        "data_nascita": p.data_nascita,
    }


def referto(r: Referto) -> dict:
    return {
        "id": r.id,
        "nome_file": r.nome_file,
        "formato": r.formato,
        "tipo": r.tipo,
        "esame": r.esame,
        "data_esame": r.data_esame,
        "autore": r.autore,
        "data_firma": r.data_firma,
        "laboratorio": r.laboratorio,
        "stato": r.stato,
        "dettaglio_stato": r.dettaglio_stato,
        "sha256": r.sha256,
        "importato_il": r.importato_il,
        "escluso_il": r.escluso_il,
        "motivo_esclusione": r.motivo_esclusione,
        "senza_data": senza_data(r),
    }


def regola(r: RegolaGravita) -> dict:
    return {
        "id": r.id,
        "codice": r.codice,
        "versione": r.versione,
        "loinc": r.loinc,
        "parametro": r.parametro,
        "unita": r.unita,
        "sotto": _numero(r.sotto),
        "sopra": _numero(r.sopra),
        "variazione": _numero(r.variazione),
        "variazione_relativa": r.variazione_relativa,
        "entro_giorni": r.entro_giorni,
        "livello": r.livello,
        "fonte": r.fonte,
        "stato": r.stato,
        "approvata_il": r.approvata_il,
        "approvata_da": r.approvata_da.username if r.approvata_da else None,
        "proposta_da": r.proposta_da.username if r.proposta_da else None,
    }


def dato(d: DatoEstratto) -> dict:
    """Origine, esito delle verifiche e regola applicata (RF-CON-03), con gli attributi del dato."""
    comune = {
        "id": d.id,
        "origine": d.origine,
        "stato": d.stato,
        "corregge_id": d.corregge_id,
        "da_decidere": bloccato(d),
        "referto": {
            "id": d.referto.id,
            "esame": d.referto.esame,
            "data_esame": d.referto.data_esame,
            "nome_file": d.referto.nome_file,
        },
        "verifiche": [{"tipo": v.tipo, "esito": v.esito, "dettaglio": v.dettaglio} for v in d.verifiche],
    }
    if isinstance(d, Reperto):
        return comune | {
            "tipo": "REPERTO",
            "frase_id": d.frase_id,
            "frase": d.frase.numero,
            "testo_frase": d.frase.testo,
            "sezione": d.frase.sezione,
            "citazione": d.citazione,
            "entita": d.entita,
            "sede": d.sede,
            "polarita": d.polarita,
            "certezza": d.certezza,
            "confronto": d.confronto,
            "data_confronto": d.data_confronto,
            "follow_up": d.follow_up,
            "referto_confronto_id": d.referto_confronto_id,
            "analizzatore": d.analizzatore,
        }
    return comune | {
        "tipo": "VALORE",
        "pagina": d.pagina,
        "riga": d.riga,
        "parametro": d.parametro,
        "loinc": d.loinc,
        "operatore": d.operatore,
        "valore": _numero(d.valore),
        "unita": d.unita,
        "range_min": _numero(d.range_min),
        "range_max": _numero(d.range_max),
        "flag_lab": d.flag_lab,
        "fuori_intervallo": d.fuori_intervallo,
        "regole": [{"codice": r.codice, "versione": r.versione, "livello": r.livello} for r in d.regole],
    }


def frase(f: Frase) -> dict:
    return {
        "id": f.id,
        "numero": f.numero,
        "inizio": f.inizio,
        "fine": f.fine,
        "sezione": f.sezione,
        "testo": f.testo,
        "copertura": f.copertura,
        "motivo": f.motivo,
        "dettaglio_copertura": f.dettaglio_copertura,
    }


def discorsiva(x: Sintesi) -> list[dict]:
    """Frasi della versione discorsiva; in quelle accettate, le parole che non vengono dai dati citati."""
    righe_del_dato: dict = {}
    for r in x.righe:
        if r.tipo == TipoFrase.RIGA_STRUTTURATA:
            for d in r.dati:
                righe_del_dato.setdefault(d.id, []).append(r.testo)
    controllo = configurazione().discorsiva
    return [
        riga(r)
        | {
            "parole_nuove": controllo.parole_nuove(r.testo, [t for d in r.dati for t in righe_del_dato.get(d.id, [])])
            if r.esito_controlli == EsitoVerifica.SUPERATA
            else []
        }
        for r in x.righe
        if r.tipo == TipoFrase.FRASE_DISCORSIVA
    ]


def riga(r: FraseSintesi) -> dict:
    return {
        "id": r.id,
        "sezione": r.sezione,
        "testo": r.testo,
        "controlli_falliti": r.controlli_falliti,
        "scartata": r.esito_controlli == EsitoVerifica.FALLITA,
        "dati": [dato(d) for d in r.dati],
    }


def intestazione_sintesi(x: Sintesi) -> dict:
    return {
        "id": x.id,
        "stato": x.stato,
        "creata_il": x.creata_il,
        "verificata_il": x.verificata_il,
        "verificata_da": x.verificata_da.username if x.verificata_da else None,
        "motivo_scarto": x.motivo_scarto,
        "versioni_regole": x.versioni_regole,
        "coda": {"totale": len(x.coda), "decisi": sum(e.decisione is not None for e in x.coda)},
    }


def elemento(e: ElementoRevisione, precedente: ElementoRevisione | None = None) -> dict:
    """precedente: la decisione sullo stesso dato in una sintesi anteriore, se c'è (RF-REV-10)."""
    origine = e.referto or (e.frase or e.dato).referto
    return {
        "id": e.id,
        "ordine": e.ordine,
        "priorita": e.priorita,
        "motivo": e.motivo,
        "decisione": e.decisione,
        "deciso_il": e.deciso_il,
        "deciso_da": e.deciso_da.username if e.deciso_da else None,
        "fonte_aperta": e.fonte_aperta,
        "durata_sec": e.durata_sec,
        "tipo": "DATO" if e.dato else "FRASE" if e.frase else "REFERTO",
        "dato": dato(e.dato) if e.dato else None,
        "frase": frase(e.frase) if e.frase else None,
        "dato_medico": dato(e.dato_medico) if e.dato_medico else None,
        "precedente": precedente
        and {
            "decisione": precedente.decisione,
            "deciso_il": precedente.deciso_il,
            "deciso_da": precedente.deciso_da.username,
        },
        "referto": referto(origine),
    }


def voce(v: VoceAudit) -> dict:
    return {
        "id": v.id,
        "istante": v.istante,
        "utente": v.autore.username,
        "azione": v.azione,
        "oggetto": v.oggetto,
        "dettagli": v.dettagli,
    }

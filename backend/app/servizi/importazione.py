"""Import dei referti e apertura degli originali (RF-IMP)."""

from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import PurePath

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adattatori.archivio import impronta
from ..dominio.identita import MANCA_LA_DATA
from ..dominio.stati import stato_di
from ..dominio.tipi import Formato, StatoReferto, StatoSintesi
from ..impostazioni import impostazioni
from ..persistenza.modelli import Paziente, Referto, Sintesi, Utente, adesso
from . import audit, composizione
from .elaborazione import archivio, identita_del_file
from .errori import Conflitto, NonTrovato, NonValido
from .pazienti import in_elenco

FORMATI = {".pdf": Formato.PDF, ".txt": Formato.TXT, ".csv": Formato.CSV, ".json": Formato.FHIR}
FORMATI_AMMESSI = "PDF, TXT, CSV, FHIR Observation (JSON)"
LUNGHEZZA_NOME = 255
FILE_MASSIMI = 100
_UTF16 = (b"\xff\xfe", b"\xfe\xff")
_CHIUSE = (StatoSintesi.OBSOLETA, StatoSintesi.SCARTATA)


def nome_sicuro(nome: str) -> str:
    """Solo il nome, senza cartelle né caratteri di controllo, entro la lunghezza della colonna."""
    pulito = "".join(c for c in PurePath(nome.replace("\\", "/")).name if c.isprintable()).strip() or "senza nome"
    if len(pulito) <= LUNGHEZZA_NOME:
        return pulito
    estensione = PurePath(pulito).suffix[:10]
    return pulito[: LUNGHEZZA_NOME - len(estensione) - 1] + "…" + estensione


def _controlla(nome: str, contenuto: bytes) -> str | None:
    """Motivo del rifiuto, oppure None se il file è ammesso (RF-IMP-02)."""
    estensione = PurePath(nome).suffix.lower()
    if estensione not in FORMATI:
        return f"formato non ammesso; formati ammessi: {FORMATI_AMMESSI}"
    if not contenuto:
        return "il file è vuoto"
    if len(contenuto) > impostazioni().dimensione_massima_mb * 1024 * 1024:
        return f"il file supera {impostazioni().dimensione_massima_mb} MB"
    if estensione == ".pdf" and not contenuto.startswith(b"%PDF-"):
        return "il contenuto non è un PDF"
    if estensione == ".json":
        try:
            radice = json.loads(contenuto)
        except (ValueError, RecursionError):
            return "il contenuto non è un JSON valido"
        if not isinstance(radice, dict) or radice.get("resourceType") not in ("Observation", "Bundle"):
            return f"il JSON non è una risorsa FHIR Observation; formati ammessi: {FORMATI_AMMESSI}"
    if estensione in (".txt", ".csv") and b"\x00" in contenuto and not contenuto.startswith(_UTF16):
        return "il contenuto non è un file di testo"
    return None


def nuova_sintesi(s: Session, paziente: Paziente) -> Sintesi:
    """Rende obsoleta la sintesi corrente, verificata o no, e ne crea una in elaborazione (RF-SIN-06)."""
    for corrente in s.scalars(
        select(Sintesi).where(Sintesi.paziente_id == paziente.id, Sintesi.stato.not_in(_CHIUSE)).with_for_update()
    ):
        corrente.stato = stato_di(corrente.stato).rendi_obsoleta()
    s.flush()
    sintesi = Sintesi(paziente_id=paziente.id, stato=StatoSintesi.IN_ELABORAZIONE)
    s.add(sintesi)
    s.flush()
    return sintesi


def _paziente(s: Session, paziente_id: uuid.UUID) -> Paziente:
    return in_elenco(s.get(Paziente, paziente_id, with_for_update=True))


def importa(s: Session, utente: Utente, paziente_id: uuid.UUID, file: list[tuple[str, bytes]]):
    """Salva i file ammessi e prepara l'elaborazione. I file rifiutati non bloccano gli altri."""
    if len(file) > FILE_MASSIMI:
        raise NonValido(f"si possono importare al massimo {FILE_MASSIMI} file per volta")
    paziente = _paziente(s, paziente_id)
    impronte = {
        sha256: escluso_il is not None
        for sha256, escluso_il in s.execute(
            select(Referto.sha256, Referto.escluso_il).where(
                Referto.paziente_id == paziente.id, Referto.stato != StatoReferto.ALTERATO
            )
        )
    }
    accettati, rifiutati = [], []
    for nome, contenuto in ((nome_sicuro(n), c) for n, c in file):
        motivo = _controlla(nome, contenuto)
        if motivo is None and (sha256 := impronta(contenuto)) in impronte:
            motivo = (
                "il referto è tra quelli tolti dal fascicolo: per usarlo di nuovo va ripristinato"
                if impronte[sha256]
                else "il referto è già nel fascicolo del paziente"
            )
        if motivo:
            rifiutati.append({"nome": nome, "motivo": motivo})
            continue
        percorso, sha256 = archivio().salva(contenuto, PurePath(nome).suffix.lower())
        impronte[sha256] = False
        referto = Referto(
            paziente_id=paziente.id,
            nome_file=nome,
            formato=FORMATI[PurePath(nome).suffix.lower()],
            percorso=percorso,
            sha256=sha256,
        )
        s.add(referto)
        accettati.append(referto)
    if not accettati:
        return None, [], rifiutati
    sintesi = nuova_sintesi(s, paziente)
    audit.registra(
        s,
        utente,
        "IMPORT",
        f"paziente {paziente.codice_fiscale}",
        f"{len(accettati)} referti: " + ", ".join(r.nome_file for r in accettati),
    )
    s.commit()
    return sintesi, accettati, rifiutati


def nel_fascicolo(s: Session, paziente: Paziente) -> list[Referto]:
    return list(s.scalars(select(Referto).where(Referto.paziente_id == paziente.id, Referto.escluso_il.is_(None))))


def _referto(s: Session, paziente_id: uuid.UUID, referto_id: uuid.UUID) -> tuple[Paziente, Referto]:
    paziente = _paziente(s, paziente_id)
    referto = s.get(Referto, referto_id)
    if referto is None or referto.paziente_id != paziente.id:
        raise NonTrovato("referto non trovato")
    return paziente, referto


def sintesi_ferma(s: Session, paziente: Paziente) -> Sintesi | None:
    """La sintesi corrente; un referto non si può cambiare mentre viene letto."""
    correnti = select(Sintesi).where(Sintesi.paziente_id == paziente.id, Sintesi.stato.not_in(_CHIUSE))
    corrente = s.scalar(correnti.with_for_update())
    if corrente is not None and corrente.stato == StatoSintesi.IN_ELABORAZIONE:
        raise Conflitto("la lettura dei referti è in corso: riprovare tra poco")
    return corrente


def _cambia_esclusione(
    s: Session, utente: Utente, paziente_id: uuid.UUID, referto_id: uuid.UUID, motivo: str | None
) -> Sintesi | None:
    paziente, referto = _referto(s, paziente_id, referto_id)
    if (referto.escluso_il is not None) == (motivo is not None):
        raise Conflitto("il referto è già stato tolto" if motivo else "il referto è già nel fascicolo")
    corrente = sintesi_ferma(s, paziente)
    if motivo is None and referto.stato == StatoReferto.COMPLETATA:
        # nel frattempo i dati del paziente possono essere cambiati (RF-PAZ-02)
        smentita, _ = identita_del_file(referto, paziente) or (None, [])
        if smentita:
            raise Conflitto(smentita)
    referto.escluso_il, referto.motivo_esclusione = (adesso(), motivo) if motivo else (None, None)
    audit.registra(
        s,
        utente,
        "ESCLUSIONE_REFERTO" if motivo else "RIPRISTINO_REFERTO",
        f"referto {referto.nome_file} del paziente {paziente.codice_fiscale}",
        motivo and f"motivo: {motivo}",
    )
    s.flush()
    sintesi = None
    if nel_fascicolo(s, paziente):
        sintesi = nuova_sintesi(s, paziente)
    elif corrente is not None:  # era l'unico referto: non c'è più nulla da sintetizzare
        corrente.stato = stato_di(corrente.stato).rendi_obsoleta()
    s.commit()
    return sintesi


def escludi(s: Session, utente: Utente, paziente_id: uuid.UUID, referto_id: uuid.UUID, motivo: str) -> Sintesi | None:
    """Toglie dal fascicolo un referto caricato per errore (RF-IMP-06). Il file resta nell'archivio e si può
    consultare; la sintesi corrente diventa obsoleta e se ne compone una nuova senza i suoi dati."""
    return _cambia_esclusione(s, utente, paziente_id, referto_id, motivo)


def ripristina(s: Session, utente: Utente, paziente_id: uuid.UUID, referto_id: uuid.UUID) -> Sintesi | None:
    return _cambia_esclusione(s, utente, paziente_id, referto_id, None)


def senza_data(r: Referto) -> bool:
    """Il referto non si è potuto leggere solo perché non riporta nessuna data."""
    return r.stato == StatoReferto.NON_INTERPRETATO and (r.dettaglio_stato or "").startswith(MANCA_LA_DATA)


def scrivi_data(
    s: Session, utente: Utente, paziente_id: uuid.UUID, referto_id: uuid.UUID, giorno: date, esame: str | None
) -> Sintesi:
    """Il medico scrive la data che il file non riporta, poi il referto viene letto di nuovo (RF-IMP-08)."""
    paziente, referto = _referto(s, paziente_id, referto_id)
    if referto.escluso_il is not None or not senza_data(referto):
        raise Conflitto("la data si può scrivere solo quando il referto non la riporta")
    if not paziente.data_nascita <= giorno <= audit.oggi():
        raise NonValido("la data dell'esame deve essere compresa tra la nascita del paziente e oggi")
    sintesi_ferma(s, paziente)
    referto.data_esame, referto.esame = giorno, referto.esame or esame
    referto.stato, referto.dettaglio_stato = StatoReferto.IN_CORSO, None
    audit.registra(
        s,
        utente,
        "DATA_REFERTO",
        f"referto {referto.nome_file} del paziente {paziente.codice_fiscale}",
        f"data dell'esame scritta dal medico: {giorno:%d/%m/%Y}",
    )
    sintesi = nuova_sintesi(s, paziente)
    s.commit()
    return sintesi


def rielabora(s: Session, utente: Utente, paziente_id: uuid.UUID) -> Sintesi:
    """Nuovo tentativo dopo un errore del servizio IA o dopo lo scarto della sintesi (DP, Figura 5.4)."""
    paziente = _paziente(s, paziente_id)
    referti = nel_fascicolo(s, paziente)
    in_errore = [r for r in referti if r.stato == StatoReferto.ERRORE]
    corrente = s.scalar(select(Sintesi).where(Sintesi.paziente_id == paziente.id, Sintesi.stato.not_in(_CHIUSE)))
    if not referti or (corrente is not None and (corrente.stato == StatoSintesi.IN_ELABORAZIONE or not in_errore)):
        raise Conflitto("non c'è nulla da rielaborare")
    for r in in_errore:
        r.stato, r.dettaglio_stato = StatoReferto.IN_CORSO, None
    sintesi = nuova_sintesi(s, paziente)
    audit.registra(
        s, utente, "RIELABORAZIONE", f"paziente {paziente.codice_fiscale}", f"{len(in_errore)} referti in errore"
    )
    s.commit()
    return sintesi


def apri_originale(s: Session, utente: Utente, referto_id: uuid.UUID) -> tuple[Referto, bytes | None, uuid.UUID | None]:
    """Ricalcola l'impronta a ogni apertura (RF-IMP-04). Se il referto è alterato restituisce None al posto
    del contenuto e, quando la sintesi era già verificata, l'identificativo della nuova elaborazione."""
    r = s.get(Referto, referto_id)
    if r is None:
        raise NonTrovato("referto non trovato")
    in_elenco(r.paziente)
    if r.stato == StatoReferto.ALTERATO:
        return r, None, None
    contenuto = archivio().leggi(r.percorso, r.sha256)
    if contenuto is not None:
        return r, contenuto, None
    r.stato, r.dettaglio_stato = StatoReferto.ALTERATO, None
    audit.registra(
        s, utente, "REFERTO_ALTERATO", f"referto {r.nome_file}", "l'impronta SHA-256 non coincide con quella registrata"
    )
    s.flush()
    sintesi = s.scalar(
        select(Sintesi).where(Sintesi.paziente_id == r.paziente_id, Sintesi.stato.not_in(_CHIUSE)).with_for_update()
    )
    da_elaborare = None
    if r.escluso_il is not None:
        pass  # i suoi dati sono già fuori dalla sintesi
    elif sintesi is not None and sintesi.stato in (StatoSintesi.DA_VERIFICARE, StatoSintesi.IN_VERIFICA):
        composizione.escludi_referto(s, sintesi, r)
    elif sintesi is not None and sintesi.stato == StatoSintesi.VERIFICATA:
        da_elaborare = nuova_sintesi(s, r.paziente).id
    s.commit()
    return r, None, da_elaborare

"""Enumerazioni e tipi di dato del dominio (diagramma delle classi, Sezione 3.5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum


class TipoReferto(StrEnum):
    LABORATORIO = "LABORATORIO"
    IMAGING = "IMAGING"


class Formato(StrEnum):
    PDF = "PDF"
    TXT = "TXT"
    CSV = "CSV"
    FHIR = "FHIR"


class StatoReferto(StrEnum):
    IN_CORSO = "IN_CORSO"
    COMPLETATA = "COMPLETATA"
    ERRORE = "ERRORE"
    NON_INTERPRETATO = "NON_INTERPRETATO"
    ALTERATO = "ALTERATO"


class Sezione(StrEnum):
    TECNICA = "TECNICA"
    REPERTI = "REPERTI"
    CONCLUSIONI = "CONCLUSIONI"


class StatoCopertura(StrEnum):
    COPERTA = "COPERTA"
    PARZIALE = "PARZIALE"
    NON_CLINICA = "NON_CLINICA"
    NON_COPERTA = "NON_COPERTA"


class MotivoNonClinica(StrEnum):
    TECNICA_ESAME = "TECNICA_ESAME"
    DATO_AMMINISTRATIVO = "DATO_AMMINISTRATIVO"


class OrigineDato(StrEnum):
    PARSER = "PARSER"
    SERVIZIO_IA = "SERVIZIO_IA"
    MEDICO = "MEDICO"


class StatoDato(StrEnum):
    VERIFICATO = "VERIFICATO"
    CON_SEGNALAZIONI = "CON_SEGNALAZIONI"
    SOSTITUITO = "SOSTITUITO"


class Polarita(StrEnum):
    PRESENTE = "PRESENTE"
    ASSENTE = "ASSENTE"


class Certezza(StrEnum):
    CERTO = "CERTO"
    PROBABILE = "PROBABILE"
    POSSIBILE = "POSSIBILE"


class EsitoConfronto(StrEnum):
    NUOVO = "NUOVO"
    INVARIATO = "INVARIATO"
    AUMENTATO = "AUMENTATO"
    RIDOTTO = "RIDOTTO"
    RISOLTO = "RISOLTO"


class TipoVerifica(StrEnum):
    V1 = "V1"
    V2 = "V2"
    V3 = "V3"
    L1 = "L1"
    L2 = "L2"
    L3 = "L3"
    L4 = "L4"
    L5 = "L5"


class EsitoVerifica(StrEnum):
    SUPERATA = "SUPERATA"
    FALLITA = "FALLITA"
    DISCORDANZA = "DISCORDANZA"


class LivelloGravita(StrEnum):
    CRITICO = "CRITICO"
    VARIAZIONE_RILEVANTE = "VARIAZIONE_RILEVANTE"


class StatoRegola(StrEnum):
    PROPOSTA = "PROPOSTA"
    APPROVATA = "APPROVATA"


class StatoSintesi(StrEnum):
    IN_ELABORAZIONE = "IN_ELABORAZIONE"
    DA_VERIFICARE = "DA_VERIFICARE"
    IN_VERIFICA = "IN_VERIFICA"
    VERIFICATA = "VERIFICATA"
    SCARTATA = "SCARTATA"
    OBSOLETA = "OBSOLETA"
    ERRORE_ELABORAZIONE = "ERRORE_ELABORAZIONE"


class TipoFrase(StrEnum):
    RIGA_STRUTTURATA = "RIGA_STRUTTURATA"
    FRASE_DISCORSIVA = "FRASE_DISCORSIVA"


class SezioneSintesi(StrEnum):
    """Nell'ordine richiesto da RF-SIN-02."""

    VALORI_CRITICI = "VALORI_CRITICI"
    VALORI_FUORI_INTERVALLO = "VALORI_FUORI_INTERVALLO"
    REPERTI_PRESENTI = "REPERTI_PRESENTI"
    REPERTI_ESCLUSI = "REPERTI_ESCLUSI"
    REPERTI_INCERTI = "REPERTI_INCERTI"
    CONFRONTI = "CONFRONTI"
    FOLLOW_UP = "FOLLOW_UP"


class Decisione(StrEnum):
    CONFERMO = "CONFERMO"
    CORREGGO = "CORREGGO"
    NON_PERTINENTE = "NON_PERTINENTE"


class Ruolo(StrEnum):
    MEDICO = "MEDICO"
    RESPONSABILE_CLINICO = "RESPONSABILE_CLINICO"
    AMMINISTRATORE = "AMMINISTRATORE"


# ------------------------------------------------------------------ tipi di dato
@dataclass
class Metadati:
    """Dati letti dall'intestazione del referto."""

    paziente: str | None = None
    codice_fiscale: str | None = None
    data_nascita: date | None = None
    esame: str | None = None
    data_esame: date | None = None
    autore: str | None = None
    data_firma: datetime | None = None
    laboratorio: str | None = None


@dataclass(frozen=True)
class FraseReferto:
    numero: int
    inizio: int
    fine: int
    sezione: Sezione | None
    testo: str


@dataclass
class RigaLaboratorio:
    riga: int
    pagina: int | None
    parametro: str
    loinc: str | None
    operatore: str | None
    valore: Decimal
    unita: str
    range_min: Decimal | None
    range_max: Decimal | None
    flag_lab: str | None  # "H" alto, "L" basso
    riga_coerente: bool = True  # controllo L1


@dataclass
class TabellaLaboratorio:
    metadati: Metadati
    intestazioni: list[str]
    celle: list[tuple[int, int | None, list[str]]]  # (riga, pagina, celle) come nel file
    valori: list[RigaLaboratorio] = field(default_factory=list)

    @property
    def righe_non_lette(self) -> list[int]:
        lette = {v.riga for v in self.valori}
        return [riga for riga, _, _ in self.celle if riga not in lette]


@dataclass(frozen=True)
class EsitoControllo:
    tipo: TipoVerifica
    esito: EsitoVerifica
    dettaglio: str | None = None


@dataclass(frozen=True)
class Interpretazione:
    """Attributi ricalcolati dall'analizzatore a regole, con le espressioni che li determinano."""

    polarita: Polarita
    certezza: Certezza
    confronto: EsitoConfronto | None
    espressione: str

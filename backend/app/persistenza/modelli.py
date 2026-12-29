"""Modelli SQLAlchemy: le classi persistenti del diagramma delle classi (UML, Figura 3.1)."""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..dominio import tipi as t
from .base import Base


def _enum(classe) -> Enum:
    """Enumerazioni salvate come testo, con un vincolo sui valori ammessi."""
    return Enum(
        classe,
        native_enum=False,
        length=30,
        values_callable=lambda c: [v.value for v in c],
        create_constraint=True,
        name=f"ck_{classe.__name__.lower()}",
    )


def _id() -> Mapped[uuid.UUID]:
    return mapped_column(primary_key=True, default=uuid.uuid4)


def _fk(tabella: str, **opzioni) -> Mapped[uuid.UUID]:
    return mapped_column(ForeignKey(f"{tabella}.id"), index=True, **opzioni)


def adesso() -> datetime:
    return datetime.now(UTC)


Istante = DateTime(timezone=True)


# ------------------------------------------------------------------ utenti
class Utente(Base):
    __tablename__ = "utente"
    id: Mapped[uuid.UUID] = _id()
    username: Mapped[str] = mapped_column(String(80), unique=True)
    password_hash: Mapped[str] = mapped_column(String(80))
    attivo: Mapped[bool] = mapped_column(default=True)
    password_cambiata_il: Mapped[datetime | None] = mapped_column(Istante)
    ruolo: Mapped[t.Ruolo] = mapped_column(_enum(t.Ruolo))
    __mapper_args__ = {"polymorphic_on": "ruolo"}


class Medico(Utente):
    __mapper_args__ = {"polymorphic_identity": t.Ruolo.MEDICO}


class ResponsabileClinico(Utente):
    __mapper_args__ = {"polymorphic_identity": t.Ruolo.RESPONSABILE_CLINICO}


class Amministratore(Utente):
    __mapper_args__ = {"polymorphic_identity": t.Ruolo.AMMINISTRATORE}


CLASSE_DEL_RUOLO = {
    t.Ruolo.MEDICO: Medico,
    t.Ruolo.RESPONSABILE_CLINICO: ResponsabileClinico,
    t.Ruolo.AMMINISTRATORE: Amministratore,
}


# ------------------------------------------------------------------ fascicolo
class Paziente(Base):
    __tablename__ = "paziente"
    __table_args__ = (
        CheckConstraint("(eliminato_il IS NULL) = (motivo_eliminazione IS NULL)", name="ck_paziente_eliminazione"),
    )
    id: Mapped[uuid.UUID] = _id()
    codice_fiscale: Mapped[str] = mapped_column(String(16), unique=True)
    nome: Mapped[str] = mapped_column(String(80))
    cognome: Mapped[str] = mapped_column(String(80))
    data_nascita: Mapped[date]
    # Un paziente eliminato esce dagli elenchi; i suoi referti restano nell'archivio (RNF-SEC-05).
    eliminato_il: Mapped[datetime | None] = mapped_column(Istante)
    motivo_eliminazione: Mapped[str | None] = mapped_column(String(500))
    referti: Mapped[list[Referto]] = relationship(back_populates="paziente")
    sintesi: Mapped[list[Sintesi]] = relationship(back_populates="paziente")


class Referto(Base):
    """Il file originale. I campi che lo descrivono si scrivono una volta sola (trigger nella migrazione)."""

    __tablename__ = "referto"
    __table_args__ = (
        CheckConstraint("(escluso_il IS NULL) = (motivo_esclusione IS NULL)", name="ck_referto_esclusione"),
    )
    id: Mapped[uuid.UUID] = _id()
    paziente_id: Mapped[uuid.UUID] = _fk("paziente")
    nome_file: Mapped[str] = mapped_column(String(255))
    formato: Mapped[t.Formato] = mapped_column(_enum(t.Formato))
    percorso: Mapped[str] = mapped_column(String(255))
    sha256: Mapped[str] = mapped_column(String(64))
    importato_il: Mapped[datetime] = mapped_column(Istante, default=adesso)
    tipo: Mapped[t.TipoReferto | None] = mapped_column(_enum(t.TipoReferto))
    esame: Mapped[str | None] = mapped_column(String(200))
    data_esame: Mapped[date | None]
    autore: Mapped[str | None] = mapped_column(String(200))
    data_firma: Mapped[datetime | None] = mapped_column(DateTime(timezone=False))
    laboratorio: Mapped[str | None] = mapped_column(String(200))
    testo_estratto: Mapped[str | None] = mapped_column(Text)
    stato: Mapped[t.StatoReferto] = mapped_column(_enum(t.StatoReferto), default=t.StatoReferto.IN_CORSO)
    dettaglio_stato: Mapped[str | None] = mapped_column(Text)
    # Un referto caricato per errore si toglie dal fascicolo, ma il file e i suoi dati restano (RNF-SEC-05).
    escluso_il: Mapped[datetime | None] = mapped_column(Istante)
    motivo_esclusione: Mapped[str | None] = mapped_column(String(500))
    paziente: Mapped[Paziente] = relationship(back_populates="referti")
    frasi: Mapped[list[Frase]] = relationship(
        back_populates="referto", order_by="Frase.numero", cascade="all, delete-orphan"
    )


class Frase(Base):
    __tablename__ = "frase"
    __table_args__ = (UniqueConstraint("referto_id", "numero"),)
    id: Mapped[uuid.UUID] = _id()
    referto_id: Mapped[uuid.UUID] = _fk("referto")
    numero: Mapped[int]
    inizio: Mapped[int]
    fine: Mapped[int]
    sezione: Mapped[t.Sezione | None] = mapped_column(_enum(t.Sezione))
    copertura: Mapped[t.StatoCopertura] = mapped_column(_enum(t.StatoCopertura), default=t.StatoCopertura.NON_COPERTA)
    motivo: Mapped[t.MotivoNonClinica | None] = mapped_column(_enum(t.MotivoNonClinica))
    dettaglio_copertura: Mapped[str | None] = mapped_column(Text)
    referto: Mapped[Referto] = relationship(back_populates="frasi")
    reperti: Mapped[list[Reperto]] = relationship(back_populates="frase")

    @property
    def testo(self) -> str:
        return (self.referto.testo_estratto or "")[self.inizio : self.fine]


# ------------------------------------------------------------------ dati estratti
class DatoEstratto(Base):
    """Radice comune di valori e reperti (ereditarietà a tabelle unite, DP 6.3)."""

    __tablename__ = "dato_estratto"
    id: Mapped[uuid.UUID] = _id()
    tipo: Mapped[str] = mapped_column(String(12))
    referto_id: Mapped[uuid.UUID] = _fk("referto")
    origine: Mapped[t.OrigineDato] = mapped_column(_enum(t.OrigineDato))
    stato: Mapped[t.StatoDato] = mapped_column(_enum(t.StatoDato), default=t.StatoDato.VERIFICATO)
    corregge_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dato_estratto.id"), unique=True)
    # «selectin»: SQLAlchemy carica questi oggetti insieme, con una query per tabella e non una per dato (RNF-PRE-02).
    referto: Mapped[Referto] = relationship(lazy="selectin")
    corregge: Mapped[DatoEstratto | None] = relationship(remote_side=[id])
    verifiche: Mapped[list[Verifica]] = relationship(
        back_populates="dato", order_by="Verifica.tipo", cascade="all, delete-orphan", lazy="selectin"
    )
    __mapper_args__ = {"polymorphic_on": "tipo", "polymorphic_abstract": True}


class Reperto(DatoEstratto):
    __tablename__ = "reperto"
    id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dato_estratto.id"), primary_key=True)
    frase_id: Mapped[uuid.UUID] = _fk("frase")
    citazione: Mapped[str] = mapped_column(Text)
    inizio: Mapped[int]
    fine: Mapped[int]
    entita: Mapped[str] = mapped_column(Text)
    sede: Mapped[str | None] = mapped_column(Text)
    polarita: Mapped[t.Polarita] = mapped_column(_enum(t.Polarita))
    certezza: Mapped[t.Certezza] = mapped_column(_enum(t.Certezza))
    confronto: Mapped[t.EsitoConfronto | None] = mapped_column(_enum(t.EsitoConfronto))
    data_confronto: Mapped[date | None]
    follow_up: Mapped[str | None] = mapped_column(Text)
    analizzatore: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # tipo di dato Interpretazione
    referto_confronto_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("referto.id"))
    frase: Mapped[Frase] = relationship(back_populates="reperti", lazy="selectin")
    referto_confronto: Mapped[Referto | None] = relationship(foreign_keys=[referto_confronto_id])
    __mapper_args__ = {"polymorphic_identity": "REPERTO", "polymorphic_load": "selectin"}


valore_regola = Table(
    "valore_regola",
    Base.metadata,
    Column("valore_id", ForeignKey("valore_lab.id", ondelete="CASCADE"), primary_key=True),
    Column("regola_id", ForeignKey("regola_gravita.id"), primary_key=True),
)


class ValoreLaboratorio(DatoEstratto):
    __tablename__ = "valore_lab"
    id: Mapped[uuid.UUID] = mapped_column(ForeignKey("dato_estratto.id"), primary_key=True)
    pagina: Mapped[int | None]
    riga: Mapped[int]
    parametro: Mapped[str] = mapped_column(String(200))
    loinc: Mapped[str | None] = mapped_column(String(20), index=True)
    operatore: Mapped[str | None] = mapped_column(String(2))
    valore: Mapped[Decimal] = mapped_column(Numeric)  # decimale esatto: «1,0» resta «1,0»
    unita: Mapped[str] = mapped_column(String(40))
    range_min: Mapped[Decimal | None] = mapped_column(Numeric)
    range_max: Mapped[Decimal | None] = mapped_column(Numeric)
    flag_lab: Mapped[str | None] = mapped_column(String(1))
    fuori_intervallo: Mapped[bool] = mapped_column(default=False)
    regole: Mapped[list[RegolaGravita]] = relationship(
        secondary=valore_regola, order_by="RegolaGravita.codice", lazy="selectin"
    )
    __mapper_args__ = {"polymorphic_identity": "VALORE", "polymorphic_load": "selectin"}


class Verifica(Base):
    __tablename__ = "verifica"
    __table_args__ = (UniqueConstraint("dato_id", "tipo"),)
    id: Mapped[uuid.UUID] = _id()
    dato_id: Mapped[uuid.UUID] = _fk("dato_estratto")
    tipo: Mapped[t.TipoVerifica] = mapped_column(_enum(t.TipoVerifica))
    esito: Mapped[t.EsitoVerifica] = mapped_column(_enum(t.EsitoVerifica))
    dettaglio: Mapped[str | None] = mapped_column(Text)
    dato: Mapped[DatoEstratto] = relationship(back_populates="verifiche")


class RegolaGravita(Base):
    __tablename__ = "regola_gravita"
    __table_args__ = (
        UniqueConstraint("codice", "versione"),
        CheckConstraint("livello <> 'CRITICO' OR sotto IS NOT NULL OR sopra IS NOT NULL", name="ck_regola_critica"),
        CheckConstraint(
            "livello <> 'VARIAZIONE_RILEVANTE' OR (variazione IS NOT NULL AND variazione_relativa IS NOT NULL "
            "AND entro_giorni IS NOT NULL)",
            name="ck_regola_variazione",
        ),
        CheckConstraint("stato <> 'APPROVATA' OR approvata_il IS NOT NULL", name="ck_regola_approvata"),
    )
    id: Mapped[uuid.UUID] = _id()
    codice: Mapped[str] = mapped_column(String(40))
    versione: Mapped[str] = mapped_column(String(10))
    loinc: Mapped[str] = mapped_column(String(20))
    parametro: Mapped[str] = mapped_column(String(200))
    unita: Mapped[str | None] = mapped_column(String(40))
    sotto: Mapped[Decimal | None] = mapped_column(Numeric)
    sopra: Mapped[Decimal | None] = mapped_column(Numeric)
    variazione: Mapped[Decimal | None] = mapped_column(Numeric)
    variazione_relativa: Mapped[bool | None]
    entro_giorni: Mapped[int | None]
    livello: Mapped[t.LivelloGravita] = mapped_column(_enum(t.LivelloGravita))
    fonte: Mapped[str] = mapped_column(Text)
    stato: Mapped[t.StatoRegola] = mapped_column(_enum(t.StatoRegola), default=t.StatoRegola.PROPOSTA)
    approvata_il: Mapped[date | None]
    proposta_da_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utente.id"))
    approvata_da_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utente.id"))
    proposta_da: Mapped[Utente | None] = relationship(foreign_keys=[proposta_da_id])
    approvata_da: Mapped[Utente | None] = relationship(foreign_keys=[approvata_da_id])


# ------------------------------------------------------------------ sintesi e revisione
class Sintesi(Base):
    __tablename__ = "sintesi"
    __table_args__ = (
        # Al più una sintesi corrente per paziente: le altre sono Obsolete o Scartate.
        Index(
            "uq_sintesi_corrente",
            "paziente_id",
            unique=True,
            postgresql_where=text("stato NOT IN ('OBSOLETA', 'SCARTATA')"),
        ),
    )
    id: Mapped[uuid.UUID] = _id()
    paziente_id: Mapped[uuid.UUID] = _fk("paziente")
    stato: Mapped[t.StatoSintesi] = mapped_column(_enum(t.StatoSintesi), default=t.StatoSintesi.IN_ELABORAZIONE)
    versioni_regole: Mapped[str] = mapped_column(Text, default="")
    creata_il: Mapped[datetime] = mapped_column(Istante, default=adesso)
    verificata_il: Mapped[datetime | None] = mapped_column(Istante)
    verificata_da_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utente.id"))
    motivo_scarto: Mapped[str | None] = mapped_column(Text)
    paziente: Mapped[Paziente] = relationship(back_populates="sintesi")
    verificata_da: Mapped[Utente | None] = relationship()
    righe: Mapped[list[FraseSintesi]] = relationship(
        back_populates="sintesi", order_by="FraseSintesi.ordine", cascade="all, delete-orphan"
    )
    coda: Mapped[list[ElementoRevisione]] = relationship(
        back_populates="sintesi", order_by="ElementoRevisione.ordine", cascade="all, delete-orphan"
    )


riga_dato = Table(
    "riga_dato",
    Base.metadata,
    Column("riga_id", ForeignKey("frase_sintesi.id", ondelete="CASCADE"), primary_key=True),
    Column("dato_id", ForeignKey("dato_estratto.id"), primary_key=True),
)


class FraseSintesi(Base):
    __tablename__ = "frase_sintesi"
    id: Mapped[uuid.UUID] = _id()
    sintesi_id: Mapped[uuid.UUID] = _fk("sintesi")
    ordine: Mapped[int]
    tipo: Mapped[t.TipoFrase] = mapped_column(_enum(t.TipoFrase))
    sezione: Mapped[t.SezioneSintesi | None] = mapped_column(_enum(t.SezioneSintesi))
    testo: Mapped[str] = mapped_column(Text)
    esito_controlli: Mapped[t.EsitoVerifica | None] = mapped_column(_enum(t.EsitoVerifica))
    controlli_falliti: Mapped[str | None] = mapped_column(String(40))
    sintesi: Mapped[Sintesi] = relationship(back_populates="righe")
    dati: Mapped[list[DatoEstratto]] = relationship(secondary=riga_dato, lazy="selectin")


class ElementoRevisione(Base):
    __tablename__ = "elemento_revisione"
    __table_args__ = (
        # Vincolo {xor} del diagramma: l'elemento riguarda un dato, una frase oppure un referto.
        CheckConstraint("num_nonnulls(dato_id, frase_id, referto_id) = 1", name="ck_elemento_xor"),
        CheckConstraint("(decisione IS NULL) = (deciso_il IS NULL)", name="ck_elemento_decisione"),
        CheckConstraint("priorita BETWEEN 1 AND 7", name="ck_elemento_priorita"),
    )
    id: Mapped[uuid.UUID] = _id()
    sintesi_id: Mapped[uuid.UUID] = _fk("sintesi")
    ordine: Mapped[int]
    priorita: Mapped[int]
    motivo: Mapped[str] = mapped_column(Text)
    dato_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dato_estratto.id"), index=True)
    frase_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("frase.id"))
    referto_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("referto.id"))
    # Dato creato dalla decisione: una correzione o un dato aggiunto (RF-REV-06, RF-REV-07).
    dato_medico_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("dato_estratto.id"))
    decisione: Mapped[t.Decisione | None] = mapped_column(_enum(t.Decisione))
    deciso_il: Mapped[datetime | None] = mapped_column(Istante)
    deciso_da_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("utente.id"))
    fonte_aperta: Mapped[bool] = mapped_column(default=False)
    durata_sec: Mapped[int | None]
    sintesi: Mapped[Sintesi] = relationship(back_populates="coda")
    dato: Mapped[DatoEstratto | None] = relationship(foreign_keys=[dato_id], lazy="selectin")
    dato_medico: Mapped[DatoEstratto | None] = relationship(foreign_keys=[dato_medico_id], lazy="selectin")
    frase: Mapped[Frase | None] = relationship(lazy="selectin")
    referto: Mapped[Referto | None] = relationship()
    deciso_da: Mapped[Utente | None] = relationship()


# ------------------------------------------------------------------ tracciabilità
class ElaborazioneLLM(Base):
    """Una richiesta al servizio IA con la sua risposta (RNF-SEC-07)."""

    __tablename__ = "elaborazione_llm"
    __table_args__ = (CheckConstraint("num_nonnulls(referto_id, sintesi_id) = 1", name="ck_elaborazione_xor"),)
    id: Mapped[uuid.UUID] = _id()
    referto_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("referto.id"), index=True)
    sintesi_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("sintesi.id"), index=True)
    modello: Mapped[str] = mapped_column(String(120))
    versione_prompt: Mapped[str] = mapped_column(String(40))
    richiesta: Mapped[str] = mapped_column(Text)
    risposta: Mapped[str] = mapped_column(Text)
    creata_il: Mapped[datetime] = mapped_column(Istante, default=adesso)


class VoceAudit(Base):
    """Registro in sola aggiunta: trigger e permessi impediscono modifiche e cancellazioni (RNF-SEC-06)."""

    __tablename__ = "audit"
    id: Mapped[uuid.UUID] = _id()
    istante: Mapped[datetime] = mapped_column(Istante, default=adesso, index=True)
    utente_id: Mapped[uuid.UUID] = _fk("utente")
    azione: Mapped[str] = mapped_column(String(40), index=True)
    oggetto: Mapped[str] = mapped_column(Text)
    dettagli: Mapped[str | None] = mapped_column(Text)
    autore: Mapped[Utente] = relationship()

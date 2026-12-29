"""schema iniziale"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paziente",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("codice_fiscale", sa.String(length=16), nullable=False),
        sa.Column("nome", sa.String(length=80), nullable=False),
        sa.Column("cognome", sa.String(length=80), nullable=False),
        sa.Column("data_nascita", sa.Date(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codice_fiscale"),
    )
    op.create_table(
        "utente",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("username", sa.String(length=80), nullable=False),
        sa.Column("password_hash", sa.String(length=80), nullable=False),
        sa.Column("attivo", sa.Boolean(), nullable=False),
        sa.Column(
            "ruolo",
            sa.Enum(
                "MEDICO",
                "RESPONSABILE_CLINICO",
                "AMMINISTRATORE",
                name="ck_ruolo",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("username"),
    )
    op.create_table(
        "audit",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("istante", sa.DateTime(timezone=True), nullable=False),
        sa.Column("utente_id", sa.Uuid(), nullable=False),
        sa.Column("azione", sa.String(length=40), nullable=False),
        sa.Column("oggetto", sa.Text(), nullable=False),
        sa.Column("dettagli", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["utente_id"],
            ["utente.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_azione"), "audit", ["azione"], unique=False)
    op.create_index(op.f("ix_audit_istante"), "audit", ["istante"], unique=False)
    op.create_index(op.f("ix_audit_utente_id"), "audit", ["utente_id"], unique=False)
    op.create_table(
        "referto",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("paziente_id", sa.Uuid(), nullable=False),
        sa.Column("nome_file", sa.String(length=255), nullable=False),
        sa.Column(
            "formato",
            sa.Enum(
                "PDF", "TXT", "CSV", "FHIR", name="ck_formato", native_enum=False, create_constraint=True, length=30
            ),
            nullable=False,
        ),
        sa.Column("percorso", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("importato_il", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "tipo",
            sa.Enum(
                "LABORATORIO", "IMAGING", name="ck_tiporeferto", native_enum=False, create_constraint=True, length=30
            ),
            nullable=True,
        ),
        sa.Column("esame", sa.String(length=200), nullable=True),
        sa.Column("data_esame", sa.Date(), nullable=True),
        sa.Column("autore", sa.String(length=200), nullable=True),
        sa.Column("data_firma", sa.DateTime(), nullable=True),
        sa.Column("laboratorio", sa.String(length=200), nullable=True),
        sa.Column("testo_estratto", sa.Text(), nullable=True),
        sa.Column(
            "stato",
            sa.Enum(
                "IN_CORSO",
                "COMPLETATA",
                "ERRORE",
                "NON_INTERPRETATO",
                "ALTERATO",
                name="ck_statoreferto",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("dettaglio_stato", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["paziente_id"],
            ["paziente.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_referto_paziente_id"), "referto", ["paziente_id"], unique=False)
    op.create_table(
        "regola_gravita",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("codice", sa.String(length=40), nullable=False),
        sa.Column("versione", sa.String(length=10), nullable=False),
        sa.Column("loinc", sa.String(length=20), nullable=False),
        sa.Column("parametro", sa.String(length=200), nullable=False),
        sa.Column("unita", sa.String(length=40), nullable=True),
        sa.Column("sotto", sa.Numeric(), nullable=True),
        sa.Column("sopra", sa.Numeric(), nullable=True),
        sa.Column("variazione", sa.Numeric(), nullable=True),
        sa.Column("variazione_relativa", sa.Boolean(), nullable=True),
        sa.Column("entro_giorni", sa.Integer(), nullable=True),
        sa.Column(
            "livello",
            sa.Enum(
                "CRITICO",
                "VARIAZIONE_RILEVANTE",
                name="ck_livellogravita",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("fonte", sa.Text(), nullable=False),
        sa.Column(
            "stato",
            sa.Enum(
                "PROPOSTA", "APPROVATA", name="ck_statoregola", native_enum=False, create_constraint=True, length=30
            ),
            nullable=False,
        ),
        sa.Column("approvata_il", sa.Date(), nullable=True),
        sa.Column("proposta_da_id", sa.Uuid(), nullable=True),
        sa.Column("approvata_da_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("livello <> 'CRITICO' OR sotto IS NOT NULL OR sopra IS NOT NULL", name="ck_regola_critica"),
        sa.CheckConstraint(
            "livello <> 'VARIAZIONE_RILEVANTE' OR (variazione IS NOT NULL AND variazione_relativa IS NOT NULL AND entro_giorni IS NOT NULL)",
            name="ck_regola_variazione",
        ),
        sa.CheckConstraint("stato <> 'APPROVATA' OR approvata_il IS NOT NULL", name="ck_regola_approvata"),
        sa.ForeignKeyConstraint(
            ["approvata_da_id"],
            ["utente.id"],
        ),
        sa.ForeignKeyConstraint(
            ["proposta_da_id"],
            ["utente.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("codice", "versione"),
    )
    op.create_table(
        "sintesi",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("paziente_id", sa.Uuid(), nullable=False),
        sa.Column(
            "stato",
            sa.Enum(
                "IN_ELABORAZIONE",
                "DA_VERIFICARE",
                "IN_VERIFICA",
                "VERIFICATA",
                "SCARTATA",
                "OBSOLETA",
                "ERRORE_ELABORAZIONE",
                name="ck_statosintesi",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("versioni_regole", sa.Text(), nullable=False),
        sa.Column("creata_il", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verificata_il", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verificata_da_id", sa.Uuid(), nullable=True),
        sa.Column("motivo_scarto", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["paziente_id"],
            ["paziente.id"],
        ),
        sa.ForeignKeyConstraint(
            ["verificata_da_id"],
            ["utente.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_sintesi_paziente_id"), "sintesi", ["paziente_id"], unique=False)
    op.create_index(
        "uq_sintesi_corrente",
        "sintesi",
        ["paziente_id"],
        unique=True,
        postgresql_where=sa.text("stato NOT IN ('OBSOLETA', 'SCARTATA')"),
    )
    op.create_table(
        "dato_estratto",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tipo", sa.String(length=12), nullable=False),
        sa.Column("referto_id", sa.Uuid(), nullable=False),
        sa.Column(
            "origine",
            sa.Enum(
                "PARSER",
                "SERVIZIO_IA",
                "MEDICO",
                name="ck_originedato",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "stato",
            sa.Enum(
                "VERIFICATO",
                "CON_SEGNALAZIONI",
                "SOSTITUITO",
                name="ck_statodato",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("corregge_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["corregge_id"],
            ["dato_estratto.id"],
        ),
        sa.ForeignKeyConstraint(
            ["referto_id"],
            ["referto.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("corregge_id"),
    )
    op.create_index(op.f("ix_dato_estratto_referto_id"), "dato_estratto", ["referto_id"], unique=False)
    op.create_table(
        "elaborazione_llm",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("referto_id", sa.Uuid(), nullable=True),
        sa.Column("sintesi_id", sa.Uuid(), nullable=True),
        sa.Column("modello", sa.String(length=120), nullable=False),
        sa.Column("versione_prompt", sa.String(length=40), nullable=False),
        sa.Column("richiesta", sa.Text(), nullable=False),
        sa.Column("risposta", sa.Text(), nullable=False),
        sa.Column("creata_il", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("num_nonnulls(referto_id, sintesi_id) = 1", name="ck_elaborazione_xor"),
        sa.ForeignKeyConstraint(
            ["referto_id"],
            ["referto.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sintesi_id"],
            ["sintesi.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_elaborazione_llm_referto_id"), "elaborazione_llm", ["referto_id"], unique=False)
    op.create_index(op.f("ix_elaborazione_llm_sintesi_id"), "elaborazione_llm", ["sintesi_id"], unique=False)
    op.create_table(
        "frase",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("referto_id", sa.Uuid(), nullable=False),
        sa.Column("numero", sa.Integer(), nullable=False),
        sa.Column("inizio", sa.Integer(), nullable=False),
        sa.Column("fine", sa.Integer(), nullable=False),
        sa.Column(
            "sezione",
            sa.Enum(
                "TECNICA",
                "REPERTI",
                "CONCLUSIONI",
                name="ck_sezione",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column(
            "copertura",
            sa.Enum(
                "COPERTA",
                "PARZIALE",
                "NON_CLINICA",
                "NON_COPERTA",
                name="ck_statocopertura",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "motivo",
            sa.Enum(
                "TECNICA_ESAME",
                "DATO_AMMINISTRATIVO",
                name="ck_motivononclinica",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column("dettaglio_copertura", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["referto_id"],
            ["referto.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("referto_id", "numero"),
    )
    op.create_index(op.f("ix_frase_referto_id"), "frase", ["referto_id"], unique=False)
    op.create_table(
        "frase_sintesi",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sintesi_id", sa.Uuid(), nullable=False),
        sa.Column("ordine", sa.Integer(), nullable=False),
        sa.Column(
            "tipo",
            sa.Enum(
                "RIGA_STRUTTURATA",
                "FRASE_DISCORSIVA",
                name="ck_tipofrase",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "sezione",
            sa.Enum(
                "VALORI_CRITICI",
                "VALORI_FUORI_INTERVALLO",
                "REPERTI_PRESENTI",
                "REPERTI_ESCLUSI",
                "REPERTI_INCERTI",
                "CONFRONTI",
                "FOLLOW_UP",
                name="ck_sezionesintesi",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column("testo", sa.Text(), nullable=False),
        sa.Column(
            "esito_controlli",
            sa.Enum(
                "SUPERATA",
                "FALLITA",
                "DISCORDANZA",
                name="ck_esitoverifica",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column("controlli_falliti", sa.String(length=40), nullable=True),
        sa.ForeignKeyConstraint(
            ["sintesi_id"],
            ["sintesi.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_frase_sintesi_sintesi_id"), "frase_sintesi", ["sintesi_id"], unique=False)
    op.create_table(
        "elemento_revisione",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("sintesi_id", sa.Uuid(), nullable=False),
        sa.Column("ordine", sa.Integer(), nullable=False),
        sa.Column("priorita", sa.Integer(), nullable=False),
        sa.Column("motivo", sa.Text(), nullable=False),
        sa.Column("dato_id", sa.Uuid(), nullable=True),
        sa.Column("frase_id", sa.Uuid(), nullable=True),
        sa.Column("referto_id", sa.Uuid(), nullable=True),
        sa.Column("dato_medico_id", sa.Uuid(), nullable=True),
        sa.Column(
            "decisione",
            sa.Enum(
                "CONFERMO",
                "CORREGGO",
                "NON_PERTINENTE",
                name="ck_decisione",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column("deciso_il", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deciso_da_id", sa.Uuid(), nullable=True),
        sa.Column("fonte_aperta", sa.Boolean(), nullable=False),
        sa.Column("durata_sec", sa.Integer(), nullable=True),
        sa.CheckConstraint("(decisione IS NULL) = (deciso_il IS NULL)", name="ck_elemento_decisione"),
        sa.CheckConstraint("num_nonnulls(dato_id, frase_id, referto_id) = 1", name="ck_elemento_xor"),
        sa.CheckConstraint("priorita BETWEEN 1 AND 7", name="ck_elemento_priorita"),
        sa.ForeignKeyConstraint(
            ["dato_id"],
            ["dato_estratto.id"],
        ),
        sa.ForeignKeyConstraint(
            ["dato_medico_id"],
            ["dato_estratto.id"],
        ),
        sa.ForeignKeyConstraint(
            ["deciso_da_id"],
            ["utente.id"],
        ),
        sa.ForeignKeyConstraint(
            ["frase_id"],
            ["frase.id"],
        ),
        sa.ForeignKeyConstraint(
            ["referto_id"],
            ["referto.id"],
        ),
        sa.ForeignKeyConstraint(
            ["sintesi_id"],
            ["sintesi.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_elemento_revisione_dato_id"), "elemento_revisione", ["dato_id"], unique=False)
    op.create_index(op.f("ix_elemento_revisione_sintesi_id"), "elemento_revisione", ["sintesi_id"], unique=False)
    op.create_table(
        "reperto",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("frase_id", sa.Uuid(), nullable=False),
        sa.Column("citazione", sa.Text(), nullable=False),
        sa.Column("inizio", sa.Integer(), nullable=False),
        sa.Column("fine", sa.Integer(), nullable=False),
        sa.Column("entita", sa.Text(), nullable=False),
        sa.Column("sede", sa.Text(), nullable=True),
        sa.Column(
            "polarita",
            sa.Enum("PRESENTE", "ASSENTE", name="ck_polarita", native_enum=False, create_constraint=True, length=30),
            nullable=False,
        ),
        sa.Column(
            "certezza",
            sa.Enum(
                "CERTO",
                "PROBABILE",
                "POSSIBILE",
                name="ck_certezza",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "confronto",
            sa.Enum(
                "NUOVO",
                "INVARIATO",
                "AUMENTATO",
                "RIDOTTO",
                "RISOLTO",
                name="ck_esitoconfronto",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=True,
        ),
        sa.Column("data_confronto", sa.Date(), nullable=True),
        sa.Column("follow_up", sa.Text(), nullable=True),
        sa.Column("analizzatore", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("referto_confronto_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["frase_id"],
            ["frase.id"],
        ),
        sa.ForeignKeyConstraint(
            ["id"],
            ["dato_estratto.id"],
        ),
        sa.ForeignKeyConstraint(
            ["referto_confronto_id"],
            ["referto.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_reperto_frase_id"), "reperto", ["frase_id"], unique=False)
    op.create_table(
        "riga_dato",
        sa.Column("riga_id", sa.Uuid(), nullable=False),
        sa.Column("dato_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["dato_id"],
            ["dato_estratto.id"],
        ),
        sa.ForeignKeyConstraint(["riga_id"], ["frase_sintesi.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("riga_id", "dato_id"),
    )
    op.create_table(
        "valore_lab",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("pagina", sa.Integer(), nullable=True),
        sa.Column("riga", sa.Integer(), nullable=False),
        sa.Column("parametro", sa.String(length=200), nullable=False),
        sa.Column("loinc", sa.String(length=20), nullable=True),
        sa.Column("operatore", sa.String(length=2), nullable=True),
        sa.Column("valore", sa.Numeric(), nullable=False),
        sa.Column("unita", sa.String(length=40), nullable=False),
        sa.Column("range_min", sa.Numeric(), nullable=True),
        sa.Column("range_max", sa.Numeric(), nullable=True),
        sa.Column("flag_lab", sa.String(length=1), nullable=True),
        sa.Column("fuori_intervallo", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["id"],
            ["dato_estratto.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_valore_lab_loinc"), "valore_lab", ["loinc"], unique=False)
    op.create_table(
        "verifica",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("dato_id", sa.Uuid(), nullable=False),
        sa.Column(
            "tipo",
            sa.Enum(
                "V1",
                "V2",
                "V3",
                "L1",
                "L2",
                "L3",
                "L4",
                "L5",
                name="ck_tipoverifica",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column(
            "esito",
            sa.Enum(
                "SUPERATA",
                "FALLITA",
                "DISCORDANZA",
                name="ck_esitoverifica",
                native_enum=False,
                create_constraint=True,
                length=30,
            ),
            nullable=False,
        ),
        sa.Column("dettaglio", sa.Text(), nullable=True),
        sa.ForeignKeyConstraint(
            ["dato_id"],
            ["dato_estratto.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("dato_id", "tipo"),
    )
    op.create_index(op.f("ix_verifica_dato_id"), "verifica", ["dato_id"], unique=False)
    op.create_table(
        "valore_regola",
        sa.Column("valore_id", sa.Uuid(), nullable=False),
        sa.Column("regola_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["regola_id"],
            ["regola_gravita.id"],
        ),
        sa.ForeignKeyConstraint(["valore_id"], ["valore_lab.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("valore_id", "regola_id"),
    )


def downgrade() -> None:
    op.drop_table("valore_regola")
    op.drop_index(op.f("ix_verifica_dato_id"), table_name="verifica")
    op.drop_table("verifica")
    op.drop_index(op.f("ix_valore_lab_loinc"), table_name="valore_lab")
    op.drop_table("valore_lab")
    op.drop_table("riga_dato")
    op.drop_index(op.f("ix_reperto_frase_id"), table_name="reperto")
    op.drop_table("reperto")
    op.drop_index(op.f("ix_elemento_revisione_sintesi_id"), table_name="elemento_revisione")
    op.drop_index(op.f("ix_elemento_revisione_dato_id"), table_name="elemento_revisione")
    op.drop_table("elemento_revisione")
    op.drop_index(op.f("ix_frase_sintesi_sintesi_id"), table_name="frase_sintesi")
    op.drop_table("frase_sintesi")
    op.drop_index(op.f("ix_frase_referto_id"), table_name="frase")
    op.drop_table("frase")
    op.drop_index(op.f("ix_elaborazione_llm_sintesi_id"), table_name="elaborazione_llm")
    op.drop_index(op.f("ix_elaborazione_llm_referto_id"), table_name="elaborazione_llm")
    op.drop_table("elaborazione_llm")
    op.drop_index(op.f("ix_dato_estratto_referto_id"), table_name="dato_estratto")
    op.drop_table("dato_estratto")
    op.drop_index(
        "uq_sintesi_corrente", table_name="sintesi", postgresql_where=sa.text("stato NOT IN ('OBSOLETA', 'SCARTATA')")
    )
    op.drop_index(op.f("ix_sintesi_paziente_id"), table_name="sintesi")
    op.drop_table("sintesi")
    op.drop_table("regola_gravita")
    op.drop_index(op.f("ix_referto_paziente_id"), table_name="referto")
    op.drop_table("referto")
    op.drop_index(op.f("ix_audit_utente_id"), table_name="audit")
    op.drop_index(op.f("ix_audit_istante"), table_name="audit")
    op.drop_index(op.f("ix_audit_azione"), table_name="audit")
    op.drop_table("audit")
    op.drop_table("utente")
    op.drop_table("paziente")

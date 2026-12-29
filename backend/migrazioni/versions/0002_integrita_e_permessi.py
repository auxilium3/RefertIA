"""integrità del registro e dei referti, permessi del ruolo applicativo

Il backend si collega con un ruolo che non è proprietario delle tabelle: non può disattivare i trigger
né cancellare o modificare il registro di audit (RNF-SEC-06) e gli originali (RNF-SEC-05).
"""

import os

from alembic import op
from sqlalchemy import text

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

APP = "refertia_app"
MODIFICABILI = (
    "utente",
    "referto",
    "frase",
    "dato_estratto",
    "reperto",
    "valore_lab",
    "verifica",
    "regola_gravita",
    "sintesi",
    "frase_sintesi",
    "elemento_revisione",
)
CANCELLABILI = (
    "frase",
    "dato_estratto",
    "reperto",
    "valore_lab",
    "valore_regola",
    "verifica",
    "frase_sintesi",
    "riga_dato",
    "elemento_revisione",
)
SCRITTI_ALL_IMPORT = ("paziente_id", "nome_file", "formato", "percorso", "sha256", "importato_il")
SCRITTI_UNA_VOLTA = ("tipo", "esame", "data_esame", "autore", "data_firma", "laboratorio")


def upgrade() -> None:
    fissi = " OR ".join(f"NEW.{c} IS DISTINCT FROM OLD.{c}" for c in SCRITTI_ALL_IMPORT)
    una_volta = " OR ".join(f"(OLD.{c} IS NOT NULL AND NEW.{c} IS DISTINCT FROM OLD.{c})" for c in SCRITTI_UNA_VOLTA)
    op.execute("""
        CREATE FUNCTION vieta_modifica() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'la tabella % è in sola aggiunta', TG_TABLE_NAME; END $$""")
    for tabella in ("audit", "elaborazione_llm"):
        op.execute(
            f"CREATE TRIGGER sola_aggiunta BEFORE UPDATE OR DELETE ON {tabella} "
            "FOR EACH ROW EXECUTE FUNCTION vieta_modifica()"
        )
        op.execute(
            f"CREATE TRIGGER sola_aggiunta_truncate BEFORE TRUNCATE ON {tabella} "
            "FOR EACH STATEMENT EXECUTE FUNCTION vieta_modifica()"
        )
    op.execute(f"""
        CREATE FUNCTION proteggi_referto() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF {fissi} OR {una_volta} THEN
            RAISE EXCEPTION 'i campi che descrivono il referto originale non si possono modificare';
          END IF;
          RETURN NEW;
        END $$""")
    op.execute(
        "CREATE TRIGGER referto_immutabile BEFORE UPDATE ON referto FOR EACH ROW EXECUTE FUNCTION proteggi_referto()"
    )
    op.execute("""
        CREATE FUNCTION proteggi_regola() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF OLD.stato = 'APPROVATA' THEN
            RAISE EXCEPTION 'una regola approvata non si modifica: si crea una nuova versione';
          END IF;
          RETURN NEW;
        END $$""")
    op.execute(
        "CREATE TRIGGER regola_immutabile BEFORE UPDATE OR DELETE ON regola_gravita "
        "FOR EACH ROW EXECUTE FUNCTION proteggi_regola()"
    )

    password = os.environ["PASSWORD_DB_APP"].replace("'", "''")
    esiste = op.get_bind().execute(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP}).scalar()
    op.execute(f"{'ALTER' if esiste else 'CREATE'} ROLE {APP} LOGIN PASSWORD '{password}'")
    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP}")
    op.execute(f"GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO {APP}")
    op.execute(f"GRANT UPDATE ON {', '.join(MODIFICABILI)} TO {APP}")
    # SELECT ... FOR UPDATE sul paziente richiede il permesso su almeno una colonna.
    op.execute(f"GRANT UPDATE (id) ON paziente TO {APP}")
    op.execute(f"GRANT DELETE ON {', '.join(CANCELLABILI)} TO {APP}")
    op.execute(f"REVOKE INSERT ON alembic_version FROM {APP}")


def downgrade() -> None:
    for tabella in ("audit", "elaborazione_llm"):
        op.execute(f"DROP TRIGGER sola_aggiunta ON {tabella}")
        op.execute(f"DROP TRIGGER sola_aggiunta_truncate ON {tabella}")
    op.execute("DROP TRIGGER referto_immutabile ON referto")
    op.execute("DROP TRIGGER regola_immutabile ON regola_gravita")
    for funzione in ("vieta_modifica", "proteggi_referto", "proteggi_regola"):
        op.execute(f"DROP FUNCTION {funzione}()")
    op.execute(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {APP}")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP}")

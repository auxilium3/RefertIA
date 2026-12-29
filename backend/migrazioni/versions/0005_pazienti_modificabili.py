"""dati anagrafici modificabili ed eliminazione dall'elenco, senza cancellare referti e sintesi (RF-PAZ-02, RF-PAZ-03)"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

MODIFICABILI = "nome, cognome, codice_fiscale, data_nascita, eliminato_il, motivo_eliminazione"


def upgrade() -> None:
    op.add_column("paziente", sa.Column("eliminato_il", sa.DateTime(timezone=True), nullable=True))
    op.add_column("paziente", sa.Column("motivo_eliminazione", sa.String(length=500), nullable=True))
    op.create_check_constraint(
        "ck_paziente_eliminazione", "paziente", "(eliminato_il IS NULL) = (motivo_eliminazione IS NULL)"
    )
    op.execute(f"GRANT UPDATE ({MODIFICABILI}) ON paziente TO refertia_app")


def downgrade() -> None:
    op.execute(f"REVOKE UPDATE ({MODIFICABILI}) ON paziente FROM refertia_app")
    op.drop_constraint("ck_paziente_eliminazione", "paziente")
    op.drop_column("paziente", "motivo_eliminazione")
    op.drop_column("paziente", "eliminato_il")

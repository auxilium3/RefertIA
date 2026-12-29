"""data dell'ultimo cambio di password: le sessioni aperte prima non valgono più (RF-AUT-05)"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("utente", sa.Column("password_cambiata_il", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("utente", "password_cambiata_il")

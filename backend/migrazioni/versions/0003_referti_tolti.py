"""referti tolti dal fascicolo senza cancellare il file (RF-IMP-06)"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("referto", sa.Column("escluso_il", sa.DateTime(timezone=True), nullable=True))
    op.add_column("referto", sa.Column("motivo_esclusione", sa.String(length=500), nullable=True))
    op.create_check_constraint("ck_referto_esclusione", "referto", "(escluso_il IS NULL) = (motivo_esclusione IS NULL)")


def downgrade() -> None:
    op.drop_constraint("ck_referto_esclusione", "referto")
    op.drop_column("referto", "motivo_esclusione")
    op.drop_column("referto", "escluso_il")

"""Migrazioni eseguite dal proprietario dello schema, non dal ruolo applicativo."""

import os

from alembic import context
from sqlalchemy import create_engine

from app.persistenza.modelli import Base

motore = create_engine(os.environ["DATABASE_URL_MIGRAZIONI"])
with motore.connect() as connessione:
    context.configure(connection=connessione, target_metadata=Base.metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()

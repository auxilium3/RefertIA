"""Connessione al database e sessioni."""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from ..impostazioni import impostazioni


class Base(DeclarativeBase):
    pass


@lru_cache
def fabbrica_sessioni() -> sessionmaker[Session]:
    motore = create_engine(impostazioni().database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)
    return sessionmaker(motore, expire_on_commit=False)


def sessione() -> Iterator[Session]:
    """Dipendenza FastAPI: una sessione per richiesta."""
    with fabbrica_sessioni()() as s:
        yield s

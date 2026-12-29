"""Impostazioni lette dalle variabili d'ambiente (file .env)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

RADICE = Path(__file__).resolve().parents[2]


class Impostazioni(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str = "postgresql+psycopg://refertia_app:refertia@localhost:5432/refertia"
    cartella_archivio: Path = RADICE / "archivio"
    cartella_config: Path = RADICE / "config"
    cartella_ia: Path = RADICE / "servizio-ia"
    cartella_dati: Path = RADICE / "dati-test"

    jwt_segreto: str = Field(min_length=32)
    jwt_durata_minuti: int = 30  # RNF-SEC-03

    bcrypt_costo: int = 12  # 2^12 passaggi; i test usano il minimo per essere veloci

    # Servizio IA (RNF-MAN-01): per cambiare adattatore basta questa variabile.
    ia_adattatore: Literal["api", "groq", "locale", "registrato"] = "registrato"
    ia_modello: str = "claude-sonnet-5-6"
    anthropic_api_key: str = ""
    groq_api_key: str = ""
    groq_modello: str = "openai/gpt-oss-120b"
    ia_locale_url: str = "http://host.docker.internal:11434"
    ia_locale_modello: str = "qwen3:8b"
    ia_timeout_secondi: float = 60
    ia_richieste_parallele: int = 4

    dati_demo: bool = True  # crea account e pazienti sintetici
    password_demo: str = "refertia-demo"  # noqa: S105 - solo account dimostrativi
    dimensione_massima_mb: int = 10


@lru_cache
def impostazioni() -> Impostazioni:
    return Impostazioni()

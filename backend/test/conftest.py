"""Preparazione dei test. I test di integrazione usano un PostgreSQL vero, con lo stesso ruolo applicativo
senza privilegi del sistema in produzione. Serve la variabile TEST_DATABASE_URL (utente proprietario)."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

import pytest

RADICE = Path(__file__).resolve().parents[2]
PROPRIETARIO = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://refertia_owner:owner@localhost:5433/refertia")
os.environ["JWT_SEGRETO"] = "segreto-usato-soltanto-nei-test-automatici"
os.environ["DATABASE_URL_MIGRAZIONI"] = PROPRIETARIO
os.environ["PASSWORD_DB_APP"] = "app"
os.environ["DATABASE_URL"] = re.sub(r"//[^@]+@", "//refertia_app:app@", PROPRIETARIO)
os.environ["IA_ADATTATORE"] = "registrato"
os.environ["BCRYPT_COSTO"] = "4"
os.environ["PASSWORD_DEMO"] = "password-di-prova"

from app.configurazione import carica  # noqa: E402
from app.impostazioni import impostazioni  # noqa: E402


@pytest.fixture(scope="session")
def conf():
    return carica(RADICE / "config")


def referto(paziente: str, inizio: str) -> Path:
    """Percorso di un referto di prova dato l'inizio del nome, per esempio referto("paziente-01", "05")."""
    return next((RADICE / "dati-test" / "referti" / paziente).glob(f"{inizio}*"))


def annotazione(percorso: Path) -> dict:
    return json.loads(
        (RADICE / "dati-test/annotazioni" / percorso.parent.name / f"{percorso.name}.json").read_text("utf-8")
    )


# ------------------------------------------------------------------ integrazione
@pytest.fixture(scope="session")
def _schema():
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text

    motore = create_engine(PROPRIETARIO, isolation_level="AUTOCOMMIT")
    with motore.connect() as c:
        c.execute(text("DROP SCHEMA public CASCADE"))
        c.execute(text("CREATE SCHEMA public"))
    cfg = Config(str(RADICE / "backend" / "alembic.ini"))
    cfg.set_main_option("script_location", str(RADICE / "backend" / "migrazioni"))
    command.upgrade(cfg, "head")
    return motore


@pytest.fixture
def proprietario(_schema):
    """Connessione del proprietario dello schema, per ispezionare o preparare il database."""
    with _schema.connect() as c:
        yield c


@pytest.fixture
def client(_schema, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from sqlalchemy import text

    from app.main import app
    from app.persistenza.modelli import Base
    from app.servizi import tentativi

    tentativi._sbagliati.clear()

    with _schema.connect() as c:  # svuota le tabelle saltando i trigger di protezione
        c.execute(text("SET session_replication_role = replica"))
        c.execute(text(f"TRUNCATE {', '.join(Base.metadata.tables)} CASCADE"))
        c.execute(text("SET session_replication_role = origin"))
    monkeypatch.setattr(impostazioni(), "cartella_archivio", tmp_path / "archivio")
    with TestClient(app) as c:
        yield c


class Sistema:
    """Scorciatoie per usare l'API nei test. Con TestClient l'elaborazione in background finisce prima
    che la chiamata di import ritorni."""

    def __init__(self, client):
        self.c = client
        self.medico = self.accedi("medico.reparto")
        self.responsabile = self.accedi("responsabile.laboratorio")
        self.amministratore = self.accedi("amministratore")

    def accedi(self, username: str, password: str = "password-di-prova") -> dict:
        r = self.c.post("/auth/login", json={"username": username, "password": password})
        assert r.status_code == 200, r.text
        return {"Authorization": f"Bearer {r.json()['token']}"}

    def get(self, url, ruolo=None, stato=200, **parametri):
        r = self.c.get(url, headers=ruolo or self.medico, params=parametri)
        assert r.status_code == stato, r.text
        return r.json()

    def post(self, url, corpo=None, ruolo=None, stato=200):
        r = self.c.post(url, headers=ruolo or self.medico, json=corpo)
        assert r.status_code == stato, r.text
        return r.json()

    def paziente(self, cognome: str) -> str:
        return next(p["id"] for p in self.get("/pazienti") if p["cognome"] == cognome)

    def importa(self, paziente_id: str, file: list, stato=202) -> dict:
        """file: percorsi, oppure coppie (nome, contenuto)."""
        parti = [("file", (f.name, f.read_bytes()) if isinstance(f, Path) else f) for f in file]
        r = self.c.post(f"/pazienti/{paziente_id}/referti", headers=self.medico, files=parti)
        assert r.status_code == stato, r.text
        return r.json()

    def fascicolo(self, cognome: str, cartella: str) -> str:
        p = self.paziente(cognome)
        self.importa(p, sorted((RADICE / "dati-test" / "referti" / cartella).glob("*")))
        return p

    def sintesi(self, paziente_id: str) -> dict:
        return self.get(f"/pazienti/{paziente_id}/sintesi")

    def righe(self, paziente_id: str) -> list[str]:
        return [r["testo"] for r in self.sintesi(paziente_id)["righe"]]

    def apri_coda(self, paziente_id: str) -> dict:
        return self.post(f"/sintesi/{self.sintesi(paziente_id)['id']}/coda/apertura")

    def decidi(self, elemento: dict, decisione="CONFERMO", stato=200, **altro) -> dict:
        corpo = {"decisione": decisione, "fonte_aperta": True, "durata_sec": 5} | altro
        r = self.c.patch(f"/elementi/{elemento['id']}", headers=self.medico, json=corpo)
        assert r.status_code == stato, r.text
        return r.json()

    def decidi_tutti(self, paziente_id: str) -> str:
        """Una decisione può rendere superflua la domanda sulla stessa frase: la coda si rilegge ogni volta."""
        coda = self.apri_coda(paziente_id)
        while aperti := [e for e in coda["elementi"] if e["decisione"] is None]:
            self.decidi(aperti[0])
            coda = self.get(f"/sintesi/{coda['id']}/coda")
        return coda["id"]


@pytest.fixture
def sistema(client):
    return Sistema(client)

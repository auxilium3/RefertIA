"""Punto di ingresso dell'API RefertIA."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, OperationalError, TimeoutError as AttesaDelDatabase

from .api import accesso, fascicolo, governo, pazienti, sintesi
from .configurazione import configurazione
from .persistenza.base import fabbrica_sessioni
from .servizi.elaborazione import riprendi_interrotte
from .servizi.errori import Conflitto, NonTrovato, NonValido, ServizioEsterno, TroppiTentativi
from .servizi.seme import prepara

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# Ai livelli più bassi la libreria che legge i PDF scriverebbe nei log il testo dei referti (RNF-PRI-04).
logging.getLogger("pdfminer").setLevel(logging.WARNING)


log = logging.getLogger("refertia.api")


@asynccontextmanager
async def ciclo_di_vita(_: FastAPI):
    configurazione()  # un errore nei file di configurazione ferma l'avvio, non la prima richiesta
    with fabbrica_sessioni()() as s:
        prepara(s)
    riprendi_interrotte()
    yield


app = FastAPI(
    title="RefertIA",
    version="1.0.0",
    lifespan=ciclo_di_vita,
    description="Prototipo didattico, non destinato all'uso clinico: sintesi verificabile dei referti con IA.",
)
for r in (accesso.router, pazienti.router, fascicolo.router, sintesi.router, governo.router):
    app.include_router(r)


@app.get("/salute", tags=["servizio"])
def salute():
    return {"stato": "ok"}


@app.exception_handler(NonTrovato)
def _non_trovato(_: Request, e: NonTrovato):
    return JSONResponse({"detail": str(e)}, 404)


@app.exception_handler(Conflitto)
def _conflitto(_: Request, e: Conflitto):
    return JSONResponse({"detail": str(e)} | e.dettagli, 409)


@app.exception_handler(NonValido)
def _non_valido(_: Request, e: NonValido):
    return JSONResponse({"detail": str(e)}, 422)


@app.exception_handler(ServizioEsterno)
def _servizio_esterno(_: Request, e: ServizioEsterno):
    return JSONResponse({"detail": str(e)}, 503)


@app.exception_handler(TroppiTentativi)
def _troppi_tentativi(_: Request, e: TroppiTentativi):
    return JSONResponse({"detail": str(e)}, 429, {"Retry-After": str(e.secondi)})


@app.exception_handler(DataError)
@app.exception_handler(UnicodeEncodeError)
def _testo_non_ammesso(_: Request, __: Exception):
    """Caratteri che il database non può conservare, per esempio il carattere nullo."""
    return JSONResponse({"detail": "i dati inviati contengono caratteri o numeri non ammessi"}, 422)


@app.exception_handler(OperationalError)
@app.exception_handler(AttesaDelDatabase)
def _database_assente(_: Request, e: Exception):
    log.error("database non raggiungibile: %s", type(e).__name__)
    return JSONResponse({"detail": "il database non risponde: riprovare tra qualche secondo"}, 503)


@app.middleware("http")
async def _risposte_riservate(richiesta: Request, prossimo):
    """I dati clinici non restano nella memoria del browser. Un errore imprevisto lascia nei log solo il suo
    tipo, perché il messaggio potrebbe contenere il testo di un referto (RNF-PRI-04)."""
    try:
        risposta = await prossimo(richiesta)
    except Exception as e:  # noqa: BLE001 - ultima difesa: l'utente riceve sempre un messaggio leggibile
        log.error("%s %s: errore imprevisto %s", richiesta.method, richiesta.scope["path"], type(e).__name__)
        risposta = JSONResponse({"detail": "errore interno: riprovare, e se si ripete avvisare l'amministratore"}, 500)
    risposta.headers["Cache-Control"] = "no-store"
    return risposta


def _in_italiano(x: dict) -> str:
    """I messaggi della libreria di validazione sono in inglese: qui quelli che un utente può incontrare."""
    c = x.get("ctx") or {}
    return {
        "missing": "campo obbligatorio",
        "string_too_short": f"servono almeno {c.get('min_length')} caratteri",
        "string_too_long": f"al massimo {c.get('max_length')} caratteri",
        "string_pattern_mismatch": "formato non valido",
        "string_type": "deve essere un testo",
        "uuid_parsing": "identificativo non valido",
        "date_from_datetime_parsing": "data non valida",
        "date_parsing": "data non valida",
        "date_type": "data non valida",
        "decimal_parsing": "deve essere un numero",
        "decimal_type": "deve essere un numero",
        "finite_number": "deve essere un numero",
        "int_parsing": "deve essere un numero intero",
        "int_type": "deve essere un numero intero",
        "decimal_max_digits": "troppe cifre",
        "decimal_max_places": f"al massimo {c.get('decimal_places')} cifre dopo la virgola",
        "greater_than": f"deve essere maggiore di {c.get('gt')}",
        "greater_than_equal": f"deve essere almeno {c.get('ge')}",
        "less_than_equal": f"deve essere al massimo {c.get('le')}",
        "enum": "valore non previsto",
        "literal_error": "valore non previsto",
        "extra_forbidden": "campo non previsto",
        "json_invalid": "il corpo della richiesta non è un JSON valido",
        "value_error": x["msg"].removeprefix("Value error, "),
    }.get(x["type"], "valore non valido")


@app.exception_handler(RequestValidationError)
def _validazione(_: Request, e: RequestValidationError):
    """Messaggi di validazione senza riportare i valori inviati (RNF-PRI-04)."""
    errori = [{"campo": ".".join(str(p) for p in x["loc"][1:]), "messaggio": _in_italiano(x)} for x in e.errors()]
    return JSONResponse(
        {
            "detail": "; ".join(f"{x['campo']}: {x['messaggio']}" if x["campo"] else x["messaggio"] for x in errori),
            "errori": errori,
        },
        422,
    )

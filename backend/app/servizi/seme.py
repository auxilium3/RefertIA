"""Dati iniziali: regole dimostrative dal file versionato (ASS-04), account e pazienti sintetici."""

from __future__ import annotations

import json
import logging
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..configurazione import configurazione
from ..dominio.tipi import LivelloGravita, Ruolo, StatoRegola
from ..impostazioni import impostazioni
from ..persistenza.modelli import CLASSE_DEL_RUOLO, Paziente, RegolaGravita, Utente
from .utenti import cifra

log = logging.getLogger("refertia.avvio")
ACCOUNT_DEMO = (
    ("medico.reparto", Ruolo.MEDICO),
    ("responsabile.laboratorio", Ruolo.RESPONSABILE_CLINICO),
    ("amministratore", Ruolo.AMMINISTRATORE),
)


def _regola(r: dict, approvatore: Utente | None) -> RegolaGravita:
    def d(x):
        return None if x is None else Decimal(str(x))

    v = r.get("variazione") or {}
    return RegolaGravita(
        codice=r["codice"],
        versione=r["versione"],
        loinc=r["parametro"]["loinc"],
        parametro=r["parametro"]["nome"],
        unita=r["unita"],
        sotto=d(r.get("sotto")),
        sopra=d(r.get("sopra")),
        variazione=d(v.get("soglia")),
        variazione_relativa=v["tipo"] == "relativa" if v else None,
        entro_giorni=v.get("entro_giorni"),
        livello=LivelloGravita(r["livello"].upper()),
        fonte=r["fonte"],
        stato=StatoRegola.APPROVATA,
        approvata_il=r["approvata_il"],
        approvata_da_id=approvatore.id if approvatore else None,
    )


def prepara(s: Session) -> None:
    """Si può ripetere a ogni avvio: aggiunge solo ciò che manca."""
    i = impostazioni()
    if i.dati_demo:
        presenti = set(s.scalars(select(Utente.username)))
        s.add_all(
            CLASSE_DEL_RUOLO[ruolo](username=nome, password_hash=cifra(i.password_demo))
            for nome, ruolo in ACCOUNT_DEMO
            if nome not in presenti
        )
        # Solo nel database vuoto: un paziente dimostrativo modificato non deve ricomparire al riavvio.
        primo_avvio = s.scalar(select(Paziente.id).limit(1)) is None
        for p in json.loads((i.cartella_dati / "pazienti.json").read_text("utf-8")):
            if primo_avvio:
                s.add(
                    Paziente(
                        codice_fiscale=p["codice_fiscale"],
                        nome=p["nome"],
                        cognome=p["cognome"],
                        data_nascita=date.fromisoformat(p["data_nascita"]),
                    )
                )
        s.flush()
    utenti = {u.username: u for u in s.scalars(select(Utente))}
    presenti = {(r.codice, r.versione): r for r in s.scalars(select(RegolaGravita))}
    for r in configurazione().regole:
        nuova = _regola(r, utenti.get(r["approvata_da"]))
        vecchia = presenti.get((nuova.codice, nuova.versione))
        if vecchia is None:
            s.add(nuova)
        elif any(
            getattr(vecchia, c) != getattr(nuova, c)
            for c in ("loinc", "unita", "sotto", "sopra", "variazione", "entro_giorni")
        ):
            log.warning(
                "regola %s v%s cambiata nel file ma già registrata: serve una nuova versione",
                nuova.codice,
                nuova.versione,
            )
    s.commit()

"""Servizio IA dietro un'interfaccia sostituibile (pattern Adapter, decisione D8, RNF-MAN-01).

ServizioIA prepara le richieste, valida le risposte e calcola la posizione delle citazioni. Le quattro
sottoclassi cambiano solo il modo di ottenere una risposta: API di Anthropic, API gratuita di Groq,
modello locale oppure risposte registrate. Nessuna di loro conosce il database (RNF-PRI-03)."""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..impostazioni import Impostazioni, impostazioni


# ------------------------------------------------------------------ risposte del modello
class _Rigido(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RepertoIA(_Rigido):
    """Reperto come lo restituisce il modello: la posizione non c'è, la calcola l'adattatore."""

    frase: int
    citazione: str
    entita: str = Field(min_length=1)
    sede: str | None
    polarita: Literal["PRESENTE", "ASSENTE"]
    certezza: Literal["CERTO", "PROBABILE", "POSSIBILE"]
    confronto: Literal["NUOVO", "INVARIATO", "AUMENTATO", "RIDOTTO", "RISOLTO"] | None
    data_confronto: date | None
    follow_up: str | None


class FraseNonClinica(_Rigido):
    frase: int
    motivo: Literal["TECNICA_ESAME", "DATO_AMMINISTRATIVO"]


class Estrazione(_Rigido):
    reperti: list[RepertoIA]
    frasi_non_cliniche: list[FraseNonClinica]


class FraseDiscorsiva(_Rigido):
    testo: str = Field(min_length=1)
    dati: list[str]


class TestoDiscorsivo(_Rigido):
    frasi: list[FraseDiscorsiva]


@dataclass(frozen=True)
class Chiamata:
    """Traccia di una richiesta, da conservare in ElaborazioneLLM (RNF-SEC-07)."""

    modello: str
    versione_prompt: str
    richiesta: str
    risposta: str


class ServizioNonDisponibile(Exception):
    pass


class RispostaNonValida(Exception):
    def __init__(self, motivo: str, chiamata: Chiamata):
        super().__init__(motivo)
        self.chiamata = chiamata


def schema_json(modello: type[BaseModel]) -> dict:
    """Schema JSON accettato dalle API: tutti i campi obbligatori, nessuna proprietà in più."""

    def pulisci(nodo):
        if isinstance(nodo, dict):
            nodo = {k: pulisci(v) for k, v in nodo.items() if k not in ("title", "default", "minLength", "description")}
            if nodo.get("type") == "object":
                nodo["required"] = list(nodo.get("properties", {}))
                nodo["additionalProperties"] = False
        elif isinstance(nodo, list):
            nodo = [pulisci(v) for v in nodo]
        return nodo

    schema = modello.model_json_schema()
    # «title» e «description» sono anche nomi possibili di campi: qui non ce ne sono.
    return pulisci(schema)


# ------------------------------------------------------------------ interfaccia
class ServizioIA(ABC):
    nome_modello: str

    def __init__(self, cartella_ia: Path):
        self._prompt = {
            nome: self._leggi_prompt(cartella_ia / "prompt" / f"{nome}.md") for nome in ("estrazione", "discorsiva")
        }

    @staticmethod
    def _leggi_prompt(percorso: Path) -> tuple[str, str]:
        """La prima riga del file è la versione: «versione: 1.0»."""
        prima, _, testo = percorso.read_text("utf-8").partition("\n")
        return f"{percorso.stem} {prima.removeprefix('versione:').strip()}", testo.strip()

    @abstractmethod
    def _chiedi(self, istruzioni: str, contenuto: str, schema: dict) -> str:
        """Invia la richiesta e restituisce il testo della risposta."""

    @staticmethod
    def prepara_testo(frasi: list[tuple[int, str | None, str]]) -> str:
        """Il servizio riceve solo le frasi numerate, già pseudonimizzate."""
        return "\n".join(f"[{numero}] ({sezione or 'SENZA SEZIONE'}) {testo}" for numero, sezione, testo in frasi)

    def _interroga(
        self, prompt: str, contenuto: str, modello: type[BaseModel], controlla: Callable
    ) -> tuple[BaseModel, Chiamata]:
        versione, istruzioni = self._prompt[prompt]
        grezza = self._chiedi(istruzioni, contenuto, schema_json(modello))
        chiamata = Chiamata(self.nome_modello, versione, contenuto, grezza)
        try:
            risposta = modello.model_validate_json(grezza)
            controlla(risposta)
        except (ValidationError, ValueError) as e:
            raise RispostaNonValida(type(e).__name__, chiamata) from e
        return risposta, chiamata

    def estrai_reperti(self, testo: str) -> tuple[Estrazione, Chiamata]:
        """testo: risultato di prepara_testo. Solleva RispostaNonValida se lo schema non è rispettato."""
        numeri = {int(n) for n in re.findall(r"^\[(\d+)\]", testo, flags=re.M)}

        def controlla(e: Estrazione):
            if not {x.frase for x in (*e.reperti, *e.frasi_non_cliniche)} <= numeri:
                raise ValueError("numero di frase inesistente")

        return self._interroga("estrazione", testo, Estrazione, controlla)

    def scrivi_sintesi(self, dati: str) -> tuple[TestoDiscorsivo, Chiamata]:
        """dati: elenco «[D1] riga della sintesi strutturata»."""
        codici = set(re.findall(r"^\[(D\d+)\]", dati, flags=re.M))

        def controlla(t: TestoDiscorsivo):
            if not t.frasi:
                raise ValueError("nessuna frase")
            if not {c for f in t.frasi for c in f.dati} <= codici:
                raise ValueError("dato inesistente")

        return self._interroga("discorsiva", dati, TestoDiscorsivo, controlla)


def posizione_citazione(citazione: str, frase: str) -> tuple[int, int]:
    """Inizio e fine della citazione nella frase; (0, 0) se non c'è, e allora V1 fallisce."""
    inizio = frase.find(citazione) if citazione else -1
    return (inizio, inizio + len(citazione)) if inizio >= 0 else (0, 0)


# ------------------------------------------------------------------ gli adattatori
class AdattatoreAPI(ServizioIA):
    """Modello via API di Anthropic, con output JSON vincolato allo schema."""

    def __init__(self, cartella_ia: Path, modello: str, chiave: str, timeout: float):
        super().__init__(cartella_ia)
        import anthropic

        self.nome_modello = modello
        self._errori = anthropic.APIError
        self._client = anthropic.Anthropic(api_key=chiave or "assente", timeout=timeout, max_retries=2)

    def _chiedi(self, istruzioni, contenuto, schema):
        try:
            r = self._client.messages.create(
                model=self.nome_modello,
                max_tokens=16000,
                system=istruzioni,
                messages=[{"role": "user", "content": contenuto}],
                output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            )
        except self._errori as e:
            raise ServizioNonDisponibile(type(e).__name__) from e
        # Una risposta interrotta (limite di token o rifiuto) non supera la validazione JSON.
        return next((b.text for b in r.content if b.type == "text"), "")


class AdattatoreGroq(ServizioIA):
    """Modello open-weight ospitato da Groq, con piano gratuito.

    Il piano gratuito limita richieste e token al minuto e al giorno. Le richieste partono quindi una alla
    volta e, quando Groq risponde 429, si aspetta il tempo che indica. Se l'attesa è lunga il limite
    esaurito è quello giornaliero: il referto va in errore e si può rielaborare più tardi."""

    URL = "https://api.groq.com/openai/v1/chat/completions"
    # Spazi e trattini tipografici: il modello li usa nelle misure, i referti e i controlli no.
    SPAZI = str.maketrans({"\u00a0": " ", "\u2009": " ", "\u202f": " ", "\u2010": "-", "\u2011": "-"})
    ATTESA_MASSIMA = 100  # secondi in tutto per una richiesta: nginx interrompe la pagina dopo 180
    MOTIVI = {
        401: "chiave GROQ_API_KEY mancante o non valida",
        403: "la chiave Groq non è abilitata a questo modello",
        404: "modello Groq inesistente: controllare GROQ_MODELLO",
        413: "referto troppo lungo per il piano gratuito di Groq",
    }

    def __init__(self, cartella_ia: Path, modello: str, chiave: str, timeout: float):
        super().__init__(cartella_ia)
        self.nome_modello, self._chiave, self._timeout = modello, chiave.strip(), timeout
        self._turno = threading.Lock()

    @classmethod
    def _senza_formati(cls, nodo):
        """L'output vincolato di Groq non prevede «format»: la data la controlla poi la validazione."""
        if isinstance(nodo, dict):
            return {k: cls._senza_formati(v) for k, v in nodo.items() if k != "format"}
        return [cls._senza_formati(v) for v in nodo] if isinstance(nodo, list) else nodo

    def _chiedi(self, istruzioni, contenuto, schema):
        if not self._chiave:
            raise ServizioNonDisponibile(self.MOTIVI[401])
        richiesta = {
            "model": self.nome_modello,
            "temperature": 0,
            "max_completion_tokens": 4000,
            "messages": [{"role": "system", "content": istruzioni}, {"role": "user", "content": contenuto}],
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": "risposta", "strict": True, "schema": self._senza_formati(schema)},
            },
        }
        if "gpt-oss" in self.nome_modello:
            richiesta |= {"reasoning_effort": "low", "include_reasoning": False}
        elif self.nome_modello.startswith("qwen/"):
            richiesta |= {"reasoning_effort": "none", "reasoning_format": "hidden"}
        with self._turno:
            return self._invia(richiesta)

    def _invia(self, richiesta: dict) -> str:
        atteso = 0.0
        while True:
            try:
                r = httpx.post(
                    self.URL,
                    timeout=self._timeout,
                    json=richiesta,
                    headers={"Authorization": f"Bearer {self._chiave}"},
                )
            except httpx.HTTPError as e:
                raise ServizioNonDisponibile(f"Groq non raggiungibile, {type(e).__name__}") from e
            if r.status_code == 429 or r.status_code >= 500:
                attesa = self._attesa(r)
                atteso += attesa
                if atteso > self.ATTESA_MASSIMA:
                    motivo = "limite del piano gratuito di Groq raggiunto" if r.status_code == 429 else "guasto di Groq"
                    raise ServizioNonDisponibile(f"{motivo}, riprovare più tardi")
                time.sleep(attesa)
                continue
            try:
                corpo = r.json()
                if r.status_code == 200:
                    # Una risposta interrotta per lunghezza non supera la validazione JSON.
                    return (corpo["choices"][0]["message"]["content"] or "").translate(self.SPAZI)
                if corpo["error"].get("code") == "json_validate_failed":
                    return ""  # risposta fuori schema: conta come non valida e si ripete (RF-EST-05)
            except (KeyError, IndexError, TypeError, AttributeError, ValueError):
                pass
            raise ServizioNonDisponibile(self.MOTIVI.get(r.status_code, f"Groq ha risposto {r.status_code}"))

    @staticmethod
    def _attesa(r: httpx.Response) -> float:
        """Secondi indicati da Groq, più un piccolo margine; 10 se non li indica."""
        try:
            return max(float(r.headers["retry-after"]), 0) + 1
        except (KeyError, ValueError):
            return 10


class AdattatoreLocale(ServizioIA):
    """Modello open-weight eseguito in locale con Ollama: nessun dato lascia il computer."""

    def __init__(self, cartella_ia: Path, modello: str, url: str, timeout: float):
        super().__init__(cartella_ia)
        self.nome_modello, self._url, self._timeout = modello, url.rstrip("/"), timeout

    def _chiedi(self, istruzioni, contenuto, schema):
        try:
            r = httpx.post(
                f"{self._url}/api/chat",
                timeout=self._timeout,
                json={
                    "model": self.nome_modello,
                    "stream": False,
                    "format": schema,
                    "options": {"temperature": 0},
                    "messages": [{"role": "system", "content": istruzioni}, {"role": "user", "content": contenuto}],
                },
            )
            r.raise_for_status()
            return r.json()["message"]["content"]
        except (httpx.HTTPError, KeyError, ValueError) as e:
            raise ServizioNonDisponibile(type(e).__name__) from e


class AdattatoreRegistrato(ServizioIA):
    """Risposte registrate in servizio-ia/registrate: servono ai test e alla demo senza Internet.

    Ogni risposta è associata all'impronta della richiesta; un referto senza registrazione risulta
    non elaborabile. La sintesi discorsiva è simulata a partire dai dati ricevuti."""

    nome_modello = "risposte-registrate"

    def __init__(self, cartella_ia: Path):
        super().__init__(cartella_ia)
        self._risposte: dict[str, str] = {}
        for f in sorted((cartella_ia / "registrate").glob("*.json")):
            voce = json.loads(f.read_text("utf-8"))
            self._risposte[voce["richiesta_sha256"]] = json.dumps(voce["risposta"], ensure_ascii=False)

    @staticmethod
    def impronta(contenuto: str) -> str:
        return hashlib.sha256(contenuto.encode("utf-8")).hexdigest()

    def _chiedi(self, istruzioni, contenuto, schema):
        if contenuto.startswith("[D"):
            return self._simula_discorsiva(contenuto)
        try:
            return self._risposte[self.impronta(contenuto)]
        except KeyError:
            raise ServizioNonDisponibile("nessuna risposta registrata per questo referto") from None

    @staticmethod
    def _simula_discorsiva(contenuto: str) -> str:
        """Trasforma ogni riga in una frase. Il primo reperto incerto diventa apposta una certezza,
        per mostrare che il controllo S3 scarta la frase."""
        frasi, errore_inserito = [], False
        for codice, tutte in re.findall(r"^\[(D\d+)\] (.+)$", contenuto, flags=re.M):
            riga, *altre = tutte.split(" / ")
            for controllo in (r for r in (riga, *altre) if r.startswith("Follow-up: ")):
                consigliato = controllo.removeprefix("Follow-up: ").split(" (")[0]
                frasi.append({"testo": f"È consigliato: {consigliato}.", "dati": [codice]})
            if riga.startswith("Follow-up: "):
                continue
            tipo, _, resto = riga.partition(": ")
            fatto = resto.split(" (")[0]
            if tipo.startswith(("Critico", "Fuori", "Variazione")):
                testo = f"Risulta {fatto}."
            elif tipo == "Assente":
                testo = f"Non si rilevano {fatto}."
            elif tipo == "Possibile" and not errore_inserito:
                testo, errore_inserito = f"È presente {fatto}.", True
            elif tipo in ("Possibile", "Probabile"):
                testo = f"Reperto {tipo.lower()}: {tipo.lower()} {fatto}."
            else:
                testo = f"È descritto: {fatto}."
            frasi.append({"testo": testo, "dati": [codice]})
        return json.dumps({"frasi": frasi}, ensure_ascii=False)


def crea_servizio(i: Impostazioni) -> ServizioIA:
    if i.ia_adattatore == "api":
        return AdattatoreAPI(i.cartella_ia, i.ia_modello, i.anthropic_api_key, i.ia_timeout_secondi)
    if i.ia_adattatore == "groq":
        return AdattatoreGroq(i.cartella_ia, i.groq_modello, i.groq_api_key, i.ia_timeout_secondi)
    if i.ia_adattatore == "locale":
        return AdattatoreLocale(i.cartella_ia, i.ia_locale_modello, i.ia_locale_url, i.ia_timeout_secondi)
    return AdattatoreRegistrato(i.cartella_ia)


@lru_cache
def servizio_ia() -> ServizioIA:
    return crea_servizio(impostazioni())

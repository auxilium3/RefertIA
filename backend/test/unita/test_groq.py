"""Adattatore per il piano gratuito di Groq. Le risposte del servizio sono simulate: nessun test usa Internet."""

import json

import httpx
import pytest

from app.adattatori import servizio_ia as modulo
from app.adattatori.servizio_ia import AdattatoreGroq, RispostaNonValida, ServizioNonDisponibile
from app.impostazioni import RADICE

TESTO = "[1] (REPERTI) Nodulo di 7 mm al lobo superiore destro."
REPERTO = {
    "frase": 1,
    "citazione": "Nodulo di 7 mm",
    "entita": "Nodulo di 7 mm",
    "sede": "lobo superiore destro",
    "polarita": "PRESENTE",
    "certezza": "CERTO",
    "confronto": None,
    "data_confronto": None,
    "follow_up": None,
}


def risposta(testo: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": testo}}]})


BUONA = json.dumps({"reperti": [REPERTO], "frasi_non_cliniche": []})


@pytest.fixture
def groq(monkeypatch):
    """Restituisce una funzione che prepara le risposte in fila; registra richieste e attese."""

    def prepara(*risposte, chiave="gsk_prova", modello="openai/gpt-oss-120b"):
        fila = list(risposte)
        ia = AdattatoreGroq(RADICE / "servizio-ia", modello, chiave, 5)
        ia.richieste, ia.attese = [], []

        def post(url, **k):
            ia.richieste.append((url, k))
            prossima = fila.pop(0)
            if isinstance(prossima, Exception):
                raise prossima
            return prossima

        monkeypatch.setattr(modulo.httpx, "post", post)
        monkeypatch.setattr(modulo.time, "sleep", ia.attese.append)
        return ia

    return prepara


@pytest.mark.requisito("RNF-MAN-01", "RF-EST-01")
def test_richiesta_con_schema_vincolato(groq):
    ia = groq(risposta(BUONA))
    estrazione, chiamata = ia.estrai_reperti(TESTO)
    assert estrazione.reperti[0].sede == "lobo superiore destro" and chiamata.modello == "openai/gpt-oss-120b"
    url, k = ia.richieste[0]
    assert url.startswith("https://api.groq.com/") and k["headers"]["Authorization"] == "Bearer gsk_prova"
    formato = k["json"]["response_format"]["json_schema"]
    assert formato["strict"] is True and '"format"' not in json.dumps(formato)
    reperto = formato["schema"]["$defs"]["RepertoIA"]
    assert set(reperto["required"]) == set(REPERTO) and reperto["additionalProperties"] is False
    assert k["json"]["messages"][1]["content"] == TESTO  # solo le frasi numerate (RNF-PRI-03)


def test_spazi_e_trattini_tipografici_diventano_normali(groq):
    ia = groq(risposta(BUONA.replace("7 mm", "7\u202fmm")))
    assert ia.estrai_reperti(TESTO)[0].reperti[0].citazione == "Nodulo di 7 mm"


def test_limite_al_minuto_aspetta_il_tempo_indicato(groq):
    ia = groq(httpx.Response(429, headers={"retry-after": "7"}), httpx.Response(503), risposta(BUONA))
    assert ia.estrai_reperti(TESTO)[0].reperti
    assert ia.attese == [8, 10] and len(ia.richieste) == 3


@pytest.mark.requisito("RNF-AFF-01")
@pytest.mark.parametrize(
    ("esito", "messaggio"),
    [
        (httpx.Response(429, headers={"retry-after": "3600"}), "limite del piano gratuito"),
        (httpx.Response(401, json={"error": {"code": "invalid_api_key"}}), "GROQ_API_KEY"),
        (httpx.Response(404, json={"error": {"code": "model_not_found"}}), "GROQ_MODELLO"),
        (httpx.Response(400, json={"error": {"message": "schema"}}), "ha risposto 400"),
        (httpx.Response(200, text="non JSON"), "ha risposto 200"),
        (httpx.ConnectError("rete"), "non raggiungibile"),
    ],
)
def test_guasti_con_un_motivo_comprensibile(groq, esito, messaggio):
    ia = groq(esito)
    with pytest.raises(ServizioNonDisponibile, match=messaggio):
        ia.estrai_reperti(TESTO)
    assert ia.attese == [] and len(ia.richieste) == 1


def test_senza_chiave_non_parte_nessuna_richiesta(groq):
    ia = groq(chiave=" ")
    with pytest.raises(ServizioNonDisponibile, match="GROQ_API_KEY"):
        ia.estrai_reperti(TESTO)
    assert ia.richieste == []


@pytest.mark.requisito("RF-EST-05")
@pytest.mark.parametrize(
    "esito",
    [
        httpx.Response(400, json={"error": {"code": "json_validate_failed"}}),
        risposta(BUONA[:40]),  # interrotta per lunghezza
        risposta(BUONA.replace('"frase": 1', '"frase": 9')),
        risposta(BUONA.replace('"data_confronto": null', '"data_confronto": "2025-02-30"')),
    ],
)
def test_risposta_fuori_schema_rifiutata(groq, esito):
    with pytest.raises(RispostaNonValida):
        groq(esito).estrai_reperti(TESTO)


@pytest.mark.requisito("RNF-MAN-01")
@pytest.mark.parametrize(
    ("modello", "attese"),
    [
        ("openai/gpt-oss-120b", {"reasoning_effort": "low", "include_reasoning": False}),
        ("qwen/qwen3.8-27b", {"reasoning_effort": "none", "reasoning_format": "hidden"}),
    ],
)
def test_ogni_modello_riceve_le_sue_impostazioni(groq, modello, attese):
    ia = groq(risposta(BUONA), modello=modello)
    ia.estrai_reperti(TESTO)
    inviata = ia.richieste[0][1]["json"]
    chiavi = {"reasoning_effort", "include_reasoning", "reasoning_format"}
    assert inviata["model"] == modello and {k: v for k, v in inviata.items() if k in chiavi} == attese

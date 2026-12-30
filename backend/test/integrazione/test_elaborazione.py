"""Import, elaborazione, integrità dei file e guasti del servizio IA."""

import hashlib
import logging

import pytest
from sqlalchemy import select, text

from app.adattatori.servizio_ia import ServizioIA, ServizioNonDisponibile, servizio_ia
from app.impostazioni import impostazioni
from app.persistenza.base import fabbrica_sessioni
from app.persistenza.modelli import ElaborazioneLLM, Paziente, Referto
from app.servizi import elaborazione
from test.conftest import RADICE, annotazione, referto


class Finto(ServizioIA):
    """Adattatore di prova: restituisce le risposte indicate, o solleva un errore."""

    nome_modello = "finto"

    def __init__(self, *risposte):
        super().__init__(RADICE / "servizio-ia")
        self.risposte, self.richieste = list(risposte), []

    def _chiedi(self, istruzioni, contenuto, schema):
        self.richieste.append(contenuto)
        risposta = self.risposte.pop(0) if len(self.risposte) > 1 else self.risposte[0]
        if isinstance(risposta, Exception):
            raise risposta
        return risposta


@pytest.fixture
def con_ia(monkeypatch):
    def imposta(*risposte):
        finto = Finto(*risposte)
        monkeypatch.setattr(elaborazione, "servizio_ia", lambda: finto)
        return finto

    return imposta


def stati(sistema, p):
    return {r["nome_file"]: r["stato"] for r in sistema.get(f"/pazienti/{p}")["referti"]}


@pytest.mark.requisito("RF-IMP-01", "RF-IMP-05", "RF-CON-01")
def test_import_multiplo(sistema):
    p = sistema.paziente("Rossi")
    esito = sistema.importa(p, [referto("paziente-01", n) for n in ("01", "03", "05")])
    assert len(esito["accettati"]) == 3 and {r["stato"] for r in esito["accettati"]} == {"IN_CORSO"}
    vista = sistema.get(f"/pazienti/{p}")
    assert [r["tipo"] for r in vista["referti"]] == ["LABORATORIO", "LABORATORIO", "IMAGING"]
    assert all(r["data_esame"] and r["stato"] == "COMPLETATA" for r in vista["referti"])
    assert vista["sintesi"]["stato"] == "DA_VERIFICARE"


@pytest.mark.requisito("RF-IMP-02")
def test_formati_ammessi(sistema):
    p = sistema.paziente("Rossi")
    misti = [referto("paziente-01", n) for n in ("01", "03", "04", "05")]
    esito = sistema.importa(p, [*misti, referto("paziente-04", "05_formato")])
    assert len(esito["accettati"]) == 4
    assert "PDF, TXT, CSV, FHIR" in esito["rifiutati"][0]["motivo"]
    sistema.importa(p, [("falso.pdf", b"non e' un pdf"), ("vuoto.txt", b""), ("altro.json", b'{"a": 1}')], 422)


@pytest.mark.requisito("RF-IMP-03")
def test_impronta(sistema):
    file = referto("paziente-01", "02")
    esito = sistema.importa(sistema.paziente("Rossi"), [file])
    assert esito["accettati"][0]["sha256"] == hashlib.sha256(file.read_bytes()).hexdigest()


def test_lo_stesso_file_non_si_importa_due_volte(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "03")])
    esito = sistema.importa(p, [referto("paziente-01", "03")], 422)
    assert "già nel fascicolo" in esito["detail"]["rifiutati"][0]["motivo"]


def test_referto_di_un_altro_paziente(sistema):
    p = sistema.paziente("Verdi")
    sistema.importa(p, [referto("paziente-01", "03")])
    (r,) = sistema.get(f"/pazienti/{p}")["referti"]
    assert r["stato"] == "NON_INTERPRETATO" and "codice fiscale" in r["dettaglio_stato"]
    assert sistema.righe(p) == []


def altera(nome_file):
    with fabbrica_sessioni()() as s:
        r = s.scalar(select(Referto).where(Referto.nome_file == nome_file))
    percorso = impostazioni().cartella_archivio / r.percorso
    percorso.chmod(0o644)
    percorso.write_bytes(percorso.read_bytes().replace(b"6,8", b"4,8") + b" ")
    return str(r.id)


@pytest.mark.requisito("RF-IMP-04")
def test_referto_alterato_all_apertura(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    coda = sistema.apri_coda(p)
    assert any("Critico: potassio" in r for r in sistema.righe(p))
    ident = altera("05_laboratorio_2026-11-14.pdf")
    assert sistema.get(f"/referti/{ident}")["alterato"] is True
    assert stati(sistema, p)["05_laboratorio_2026-11-14.pdf"] == "ALTERATO"
    assert not any("14/11/2026), regola" in r or "potassio 6,8" in r for r in sistema.righe(p))
    elementi = sistema.get(f"/sintesi/{coda['id']}/coda")["elementi"]
    assert [e["priorita"] for e in elementi if e["tipo"] == "REFERTO"] == [2]
    assert not [e for e in elementi if e["tipo"] == "DATO" and e["referto"]["id"] == ident]
    assert sistema.c.get(f"/referti/{ident}/originale", headers=sistema.medico).status_code == 409


@pytest.mark.requisito("RF-IMP-04")
def test_referto_alterato_prima_di_una_nuova_elaborazione(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "05")])
    altera("05_laboratorio_2026-11-14.pdf")
    sistema.importa(p, [referto("paziente-01", "03")])
    assert stati(sistema, p)["05_laboratorio_2026-11-14.pdf"] == "ALTERATO"
    assert sistema.righe(p) == ["Fuori intervallo (alto): glucosio 112 mg/dL (10/11/2026)"]


@pytest.mark.requisito("RF-IMP-04", "RF-SIN-06")
def test_referto_alterato_dopo_la_verifica(sistema):
    """Una sintesi Verificata non cambia contenuto: diventa Obsoleta e se ne compone una nuova."""
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "05"), referto("paziente-01", "03")])
    vecchia = sistema.decidi_tutti(p)
    sistema.post(f"/sintesi/{vecchia}/conferma")
    sistema.get(f"/referti/{altera('05_laboratorio_2026-11-14.pdf')}")
    nuova = sistema.sintesi(p)
    assert nuova["id"] != vecchia and nuova["stato"] == "DA_VERIFICARE" and len(nuova["righe"]) == 1


@pytest.mark.requisito("RF-LAB-02", "RF-LAB-03", "RF-LAB-04", "RF-GRA-04", "RNF-AFF-02")
def test_casi_limite_di_laboratorio(sistema):
    p = sistema.paziente("Gialli")
    sistema.importa(p, sorted((RADICE / "dati-test/referti/paziente-04").glob("*.csv")))
    assert list(stati(sistema, p).values()).count("COMPLETATA") == 3
    motivi = [e["motivo"] for e in sistema.apri_coda(p)["elementi"]]
    assert sum("letti 2 valori su 3 righe: controllare la riga 2" in m for m in motivi) == 1
    assert sum("referto non interpretato" in m for m in motivi) == 1
    assert sum("diversa da quella della regola" in m for m in motivi) == 1
    assert [sum(f"controllo fallito L{n}" in m for m in motivi) for n in range(1, 6)] == [1] * 5
    assert not any("Critico" in r for r in sistema.righe(p))
    non_interpretato = next(r for r in sistema.get(f"/pazienti/{p}")["referti"] if r["stato"] == "NON_INTERPRETATO")
    assert "Potassio" in sistema.get(f"/referti/{non_interpretato['id']}")["testo"]  # resta consultabile


@pytest.mark.requisito("RNF-AFF-02")
def test_un_referto_non_riconosciuto_non_blocca_gli_altri_sette(sistema):
    p = sistema.paziente("Rossi")
    file = sorted((RADICE / "dati-test/referti/paziente-01").glob("*"))[:7]
    sistema.importa(p, [*file, ("strano.csv", b"a;b\n1;2\n")])
    assert sorted(stati(sistema, p).values()) == ["COMPLETATA"] * 7 + ["NON_INTERPRETATO"]


@pytest.mark.requisito("RF-EST-02", "RF-EST-03", "RF-CON-03")
def test_reperto_con_citazione_attributi_e_verifiche(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    follow_up = sistema.get(f"/pazienti/{p}/follow-up")
    r = next(x for x in follow_up if x["entita"] == "Nodulo di 6 mm")
    assert (r["polarita"], r["certezza"], r["confronto"], r["data_confronto"], r["follow_up"]) == (
        "PRESENTE",
        "CERTO",
        "INVARIATO",
        "2026-03-12",
        "controllo a 12 mesi",
    )
    assert r["origine"] == "SERVIZIO_IA" and [(v["tipo"], v["esito"]) for v in r["verifiche"]] == [
        (f"V{n}", "SUPERATA") for n in (1, 2, 3)
    ]
    referto_aperto = sistema.get(f"/referti/{r['referto']['id']}")
    f = next(x for x in referto_aperto["frasi"] if x["numero"] == r["frase"])
    assert r["citazione"] in referto_aperto["testo"][f["inizio"] : f["fine"]]


@pytest.mark.requisito("RF-VER-03")
def test_esame_di_confronto(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "08")])
    nodulo = sistema.get(f"/pazienti/{p}/follow-up")[0]
    v2 = next(v for v in nodulo["verifiche"] if v["tipo"] == "V2")
    assert v2["esito"] == "FALLITA" and "confronto" in v2["dettaglio"] and nodulo["referto_confronto_id"] is None
    assert any("nodulo di 6 mm" in r for r in sistema.righe(p))  # il reperto si vede comunque, con la segnalazione
    sistema.importa(p, [referto("paziente-01", "01")])  # arriva la TC di marzo
    nodulo = next(x for x in sistema.get(f"/pazienti/{p}/follow-up") if x["entita"] == "Nodulo di 6 mm")
    assert nodulo["referto_confronto_id"] and nodulo["stato"] == "VERIFICATO"


@pytest.mark.requisito("RF-COP-03", "RF-EST-04", "RF-COP-01")
def test_vista_del_referto_con_copertura(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    tc = next(r for r in sistema.get(f"/pazienti/{p}")["referti"] if r["nome_file"].startswith("08"))
    vista = sistema.get(f"/referti/{tc['id']}")
    assert vista["conteggio"] == {"COPERTA": 7, "PARZIALE": 0, "NON_CLINICA": 2, "NON_COPERTA": 1}
    (scoperta,) = [f for f in vista["frasi"] if f["copertura"] == "NON_COPERTA"]
    assert scoperta["testo"] == "Versamento pleurico sinistro di entità lieve."
    assert {f["motivo"] for f in vista["frasi"] if f["copertura"] == "NON_CLINICA"} == {
        "TECNICA_ESAME",
        "DATO_AMMINISTRATIVO",
    }


@pytest.mark.requisito("RF-COP-03")
def test_referto_di_25_frasi_con_2_non_coperte(sistema, con_ia):
    import json

    frasi = [f"Reperto numero {i} regolare." for i in range(1, 26)]
    vuoto = {
        "sede": None,
        "polarita": "PRESENTE",
        "certezza": "CERTO",
        "confronto": None,
        "data_confronto": None,
        "follow_up": None,
    }
    reperti = [{"frase": i, "citazione": frasi[i - 1], "entita": f"Reperto numero {i}"} | vuoto for i in range(1, 24)]
    con_ia(json.dumps({"reperti": reperti, "frasi_non_cliniche": []}))
    p = sistema.paziente("Rossi")
    sistema.importa(p, [("lungo.txt", ("Esame: TC\nData esame: 01/02/2026\n\nREPERTI\n" + " ".join(frasi)).encode())])
    (r,) = sistema.get(f"/pazienti/{p}")["referti"]
    assert sistema.get(f"/referti/{r['id']}")["conteggio"] == {
        "COPERTA": 23,
        "PARZIALE": 0,
        "NON_CLINICA": 0,
        "NON_COPERTA": 2,
    }


@pytest.mark.requisito("RF-EST-05")
@pytest.mark.parametrize(
    "risposta",
    [
        "non è JSON",
        '{"reperti": []}',
        '{"reperti": [], "frasi_non_cliniche": [{"frase": 99, "motivo": "TECNICA_ESAME"}]}',
    ],
)
def test_due_risposte_non_valide(sistema, con_ia, risposta):
    finto, p = con_ia(risposta), sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "01")])
    (r,) = sistema.get(f"/pazienti/{p}")["referti"]
    assert r["stato"] == "ERRORE" and len(finto.richieste) == 2
    assert "Nodulo polmonare" in sistema.get(f"/referti/{r['id']}")["testo"]
    assert sistema.get(f"/pazienti/{p}")["sintesi"]["stato"] == "ERRORE_ELABORAZIONE"


@pytest.mark.requisito("RF-EST-05")
def test_la_seconda_risposta_puo_essere_valida(sistema, con_ia):
    richiesta = {}
    vera = servizio_ia()
    finto, p = con_ia("{}", "{}"), sistema.paziente("Rossi")

    def chiedi(istruzioni, contenuto, schema):
        richiesta["volte"] = richiesta.get("volte", 0) + 1
        return "{}" if richiesta["volte"] == 1 else vera._chiedi(istruzioni, contenuto, schema)

    finto._chiedi = chiedi
    sistema.importa(p, [referto("paziente-01", "01")])
    assert richiesta["volte"] == 2 and stati(sistema, p) == {"01_tc-torace_2026-03-12.txt": "COMPLETATA"}


@pytest.mark.requisito("RNF-AFF-01", "RF-CON-01")
def test_guasto_del_servizio_ia_a_meta_elaborazione(sistema, con_ia, monkeypatch):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "01")])
    con_ia(ServizioNonDisponibile("APIConnectionError"))
    sistema.importa(p, [referto("paziente-01", n) for n in ("02", "05", "06")])
    assert sorted(stati(sistema, p).values()) == ["COMPLETATA", "COMPLETATA", "ERRORE", "ERRORE"]
    righe = sistema.righe(p)
    assert any("nodulo polmonare" in r for r in righe) and any("Critico: potassio" in r for r in righe)
    for r in sistema.get(f"/pazienti/{p}")["referti"]:
        assert sistema.get(f"/referti/{r['id']}")["alterato"] is False
    monkeypatch.undo()  # il servizio torna disponibile: nuovo tentativo
    monkeypatch.setattr(impostazioni(), "cartella_archivio", impostazioni().cartella_archivio)


def test_rielaborazione_dopo_un_guasto(sistema, con_ia, monkeypatch):
    p, vero = sistema.paziente("Rossi"), servizio_ia()
    sistema.post(f"/pazienti/{p}/elaborazione", stato=409)
    con_ia(ServizioNonDisponibile("prova"))
    sistema.importa(p, [referto("paziente-01", "01")])
    monkeypatch.setattr(elaborazione, "servizio_ia", lambda: vero)
    sistema.post(f"/pazienti/{p}/elaborazione", stato=202)
    assert list(stati(sistema, p).values()) == ["COMPLETATA"] and sistema.sintesi(p)["stato"] == "DA_VERIFICARE"
    sistema.post(f"/pazienti/{p}/elaborazione", stato=409)


@pytest.mark.requisito("RNF-PRI-02", "RNF-PRI-03", "RNF-SEC-07")
def test_al_servizio_ia_non_arrivano_identificativi(sistema):
    for cognome, cartella in (("Rossi", "paziente-01"), ("Verdi", "paziente-02"), ("Bianchi", "paziente-03")):
        sistema.fascicolo(cognome, cartella)
    with fabbrica_sessioni()() as s:
        richieste = list(s.scalars(select(ElaborazioneLLM)))
        pazienti = list(s.scalars(select(Paziente)))
    assert len(richieste) == 13
    for x in richieste:
        assert x.modello and x.versione_prompt and x.risposta and x.creata_il
        assert all(riga.startswith("[") for riga in x.richiesta.splitlines())  # solo frasi numerate
        for p in pazienti:
            for dato in (p.nome, p.cognome, p.codice_fiscale, f"{p.data_nascita:%d/%m/%Y}"):
                assert dato not in x.richiesta
    assert any("XXXXX XXXXX, nato il XX/XX/XXXX" in x.richiesta for x in richieste)


@pytest.mark.requisito("RNF-PRI-04")
def test_i_log_non_contengono_il_testo_dei_referti(sistema, caplog, con_ia):
    with caplog.at_level(logging.DEBUG):
        sistema.fascicolo("Rossi", "paziente-01")
        con_ia(RuntimeError("Nodulo di 6 mm al lobo superiore destro"))
        sistema.fascicolo("Bianchi", "paziente-03")
    assert "errore imprevisto RuntimeError" in caplog.text
    frasi = [
        f["testo"] for n in ("01", "02", "06", "07", "08") for f in annotazione(referto("paziente-01", n))["frasi"]
    ]
    assert len(frasi) > 10 and not [f for f in frasi if f in caplog.text]
    assert "Nodulo di 6 mm" not in caplog.text and "RSSMRA58E14X000T" not in caplog.text


def test_elaborazione_interrotta_da_un_riavvio(sistema, proprietario, monkeypatch):
    import threading

    p = sistema.paziente("Rossi")
    monkeypatch.setattr("app.api.fascicolo.elabora", lambda _: None)  # il server si ferma prima del job
    sistema.importa(p, [referto("paziente-01", "03")])
    assert sistema.sintesi(p)["stato"] == "IN_ELABORAZIONE"
    elaborazione.riprendi_interrotte()
    for t in threading.enumerate():
        if t.daemon and t is not threading.current_thread() and "elabora" in repr(getattr(t, "_target", "")) + t.name:
            t.join(10)
    assert sistema.sintesi(p)["stato"] == "DA_VERIFICARE"


@pytest.mark.requisito("RF-IMP-05")
def test_avanzamento(sistema):
    p = sistema.paziente("Rossi")
    esito = sistema.importa(p, [referto("paziente-01", "03")])
    a = sistema.get(f"/elaborazioni/{esito['elaborazione_id']}")
    assert a == {
        "id": esito["elaborazione_id"],
        "in_corso": False,
        "stato_sintesi": "DA_VERIFICARE",
        "referti_totali": 1,
        "referti_pronti": 1,
    }


@pytest.mark.requisito("RNF-MAN-01")
def test_cambiare_adattatore_richiede_solo_la_configurazione():
    from app.adattatori.servizio_ia import (
        AdattatoreAPI,
        AdattatoreGroq,
        AdattatoreLocale,
        AdattatoreRegistrato,
        crea_servizio,
    )

    classi = {
        "api": AdattatoreAPI,
        "groq": AdattatoreGroq,
        "locale": AdattatoreLocale,
        "registrato": AdattatoreRegistrato,
    }
    for nome, classe in classi.items():
        assert type(crea_servizio(impostazioni().model_copy(update={"ia_adattatore": nome}))) is classe


def test_vincolo_xor_nel_database(sistema, proprietario):
    from sqlalchemy.exc import DBAPIError

    p = sistema.fascicolo("Rossi", "paziente-01")
    with pytest.raises(DBAPIError, match="ck_elemento_xor"):
        proprietario.execute(text("UPDATE elemento_revisione SET dato_id = NULL, frase_id = NULL, referto_id = NULL"))
    assert sistema.sintesi(p)["coda"]["totale"] > 0


# ------------------------------------------------------------------ referti caricati per errore
def _togli(sistema, p, r, stato=202, motivo="file sbagliato"):
    return sistema.post(f"/pazienti/{p}/referti/{r['id']}/esclusione", {"motivo": motivo}, stato=stato)


@pytest.mark.requisito("RF-IMP-06", "RF-SIN-06", "RNF-SEC-05")
def test_togliere_e_ripristinare_un_referto(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    sistema.post(f"/sintesi/{sistema.decidi_tutti(p)}/conferma")
    prima = sistema.righe(p)
    lab = next(r for r in sistema.get(f"/pazienti/{p}")["referti"] if r["nome_file"].startswith("05"))
    assert any("potassio 6,8" in r for r in prima)

    _togli(sistema, p, lab, stato=422, motivo="")
    _togli(sistema, p, lab)
    nuova = sistema.sintesi(p)
    assert nuova["stato"] == "DA_VERIFICARE"  # anche se la precedente era verificata
    assert not any("potassio 6,8" in r["testo"] for r in nuova["righe"])
    assert lab["id"] not in {d["referto"]["id"] for r in nuova["righe"] for d in r["dati"]}
    coda = sistema.apri_coda(p)
    assert lab["id"] not in {e["referto"]["id"] for e in coda["elementi"]}
    assert len(sistema.get(f"/pazienti/{p}/andamento", loinc="2823-3")["valori"]) == 2

    vista = sistema.get(f"/pazienti/{p}")
    tolto = next(r for r in vista["referti"] if r["id"] == lab["id"])
    assert tolto["escluso_il"] and tolto["motivo_esclusione"] == "file sbagliato"
    assert next(x for x in sistema.get("/pazienti") if x["id"] == p)["referti"] == 7
    originale = sistema.c.get(f"/referti/{lab['id']}/originale", headers=sistema.medico).content
    assert originale == referto("paziente-01", "05").read_bytes()
    assert "ripristinato" in sistema.importa(p, [referto("paziente-01", "05")], 422)["detail"]["rifiutati"][0]["motivo"]
    _togli(sistema, p, lab, stato=409)

    sistema.post(f"/pazienti/{p}/referti/{lab['id']}/ripristino", stato=202)
    assert any("potassio 6,8" in r for r in sistema.righe(p))
    azioni = [v["azione"] for v in sistema.get("/audit", sistema.responsabile)["voci"]]
    assert "ESCLUSIONE_REFERTO" in azioni and "RIPRISTINO_REFERTO" in azioni


@pytest.mark.requisito("RF-IMP-06", "RF-VER-03")
def test_togliere_l_esame_di_confronto(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "01"), referto("paziente-01", "08")])
    marzo = next(r for r in sistema.get(f"/pazienti/{p}")["referti"] if r["nome_file"].startswith("01"))
    _togli(sistema, p, marzo)
    nodulo = next(x for x in sistema.get(f"/pazienti/{p}/follow-up") if x["entita"] == "Nodulo di 6 mm")
    assert nodulo["referto_confronto_id"] is None and nodulo["stato"] == "CON_SEGNALAZIONI"


@pytest.mark.requisito("RF-IMP-06")
def test_togliere_l_unico_referto_svuota_il_fascicolo(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "03")])
    (unico,) = sistema.get(f"/pazienti/{p}")["referti"]
    altro = sistema.paziente("Verdi")
    _togli(sistema, altro, unico, stato=404)  # il referto è di un altro paziente
    assert _togli(sistema, p, unico) == {"elaborazione_id": None}
    assert sistema.get(f"/pazienti/{p}")["sintesi"] is None
    sistema.get(f"/pazienti/{p}/sintesi", stato=404)
    voce = next(x for x in sistema.get("/pazienti") if x["id"] == p)
    assert voce["referti"] == 0 and voce["stato_sintesi"] is None
    sistema.post(f"/pazienti/{p}/elaborazione", stato=409)
    sistema.post(f"/pazienti/{p}/referti/{unico['id']}/ripristino", stato=202)
    assert sistema.sintesi(p)["stato"] == "DA_VERIFICARE"


@pytest.mark.requisito("RF-IMP-06")
def test_non_si_toglie_un_referto_durante_la_lettura(sistema, monkeypatch):
    p = sistema.paziente("Rossi")
    monkeypatch.setattr("app.api.fascicolo.elabora", lambda _: None)
    sistema.importa(p, [referto("paziente-01", "03")])
    _togli(sistema, p, sistema.get(f"/pazienti/{p}")["referti"][0], stato=409)


@pytest.mark.requisito("RNF-MAN-01", "RNF-PRI-02")
def test_fascicolo_e_discorsiva_con_groq(sistema, monkeypatch):
    """Percorso completo con l'adattatore Groq: le risposte del servizio sono quelle registrate."""
    import httpx

    from app.adattatori.servizio_ia import AdattatoreGroq
    from app.servizi import discorsiva

    registrato, inviate = servizio_ia(), []

    def post(url, json, **_):
        inviate.append(json["messages"][1]["content"])
        testo = registrato._chiedi("", inviate[-1], {})
        return httpx.Response(200, json={"choices": [{"message": {"content": testo}}]})

    groq = AdattatoreGroq(impostazioni().cartella_ia, "openai/gpt-oss-120b", "gsk_prova", 5)
    monkeypatch.setattr("app.adattatori.servizio_ia.httpx.post", post)
    for modulo in (elaborazione, discorsiva):
        monkeypatch.setattr(modulo, "servizio_ia", lambda: groq)
    p = sistema.fascicolo("Rossi", "paziente-01")
    s = sistema.sintesi(p)
    assert s["stato"] == "DA_VERIFICARE" and s["modelli"]["estrazione"] == ["openai/gpt-oss-120b"]
    assert sistema.post(f"/sintesi/{s['id']}/discorsiva")
    assert sistema.sintesi(p)["modelli"]["discorsiva"] == "openai/gpt-oss-120b"
    assert len(inviate) == 6 and not any("Rossi" in x or "RSSMRA" in x for x in inviate)

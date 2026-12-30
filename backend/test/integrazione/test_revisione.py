"""Sintesi, coda, decisioni, conferma, regole e consultazione."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from test.conftest import referto

REPERTO = {"entita": "versamento pleurico", "sede": "sinistra", "polarita": "PRESENTE", "certezza": "CERTO"}


@pytest.fixture
def demo(sistema):
    """Il paziente della demo, con gli otto referti già elaborati."""
    return sistema.fascicolo("Rossi", "paziente-01")


def trova(coda, testo):
    return next(e for e in coda["elementi"] if testo in str(e["dato"] or e["frase"]))


@pytest.mark.requisito("RF-CON-01", "RF-SIN-02", "RF-SIN-03", "RF-GRA-02", "RF-GRA-03", "RF-GRA-05")
def test_sintesi_della_demo(sistema, demo):
    s = sistema.sintesi(demo)
    righe = [r["testo"] for r in s["righe"]]
    assert righe[0] == "Critico: potassio 6,8 mmol/L (14/11/2026), regola LAB-K-02 v1.1"
    assert (
        "Fuori intervallo (alto): creatinina 2,5 mg/dL (14/11/2026); variazione rilevante da 1,0 "
        "del 10/11/2026, regola LAB-CREA-V01 v1.0" in righe
    )
    assert (
        "Fuori intervallo (alto): creatinina 1,6 mg/dL (13/11/2026); variazione rilevante da 1,0 "
        "del 10/11/2026, regola LAB-CREA-V01 v1.0" in righe
    )
    assert "Assente: lesioni focali epatiche (TC addome del 12/09/2026)" in righe
    assert (
        "Follow-up: controllo a 12 mesi, per nodulo di 6 mm, lobo superiore destro (TC torace del 15/11/2026)" in righe
    )
    assert list(dict.fromkeys(r["sezione"] for r in s["righe"])) == [
        "VALORI_CRITICI",
        "VALORI_FUORI_INTERVALLO",
        "REPERTI_PRESENTI",
        "REPERTI_ESCLUSI",
        "REPERTI_INCERTI",
        "CONFRONTI",
        "FOLLOW_UP",
    ]
    assert len(sistema.get(f"/pazienti/{demo}")["referti"]) == 8 and "LAB-K-02 v1.1" in s["versioni_regole"]


@pytest.mark.requisito("RF-SIN-01")
def test_la_composizione_non_usa_il_servizio_ia(sistema, demo, monkeypatch):
    def vietato():
        raise AssertionError("servizio IA chiamato")

    monkeypatch.setattr("app.servizi.elaborazione.servizio_ia", vietato)
    sistema.post(f"/sintesi/{sistema.sintesi(demo)['id']}/scarta", {"motivo": "prova di ricomposizione"})
    sistema.post(f"/pazienti/{demo}/elaborazione", stato=202)
    assert len(sistema.righe(demo)) > 20


@pytest.mark.requisito("RF-REV-01", "RF-REV-02", "RF-GRA-01")
def test_apertura_e_ordine_della_coda(sistema, demo):
    coda = sistema.apri_coda(demo)
    assert coda["stato"] == "IN_VERIFICA"
    classi = [e["priorita"] for e in coda["elementi"]]
    assert classi == sorted(classi) and classi[0] == 1
    assert "potassio" in coda["elementi"][0]["dato"]["parametro"].lower()
    nomi = [e["dato"]["parametro"] for e in coda["elementi"] if e["dato"] and e["dato"]["tipo"] == "VALORE"]
    assert "Sodio" not in nomi  # fuori intervallo senza controlli falliti: in sintesi, non in coda


@pytest.mark.requisito("RF-REV-01")
def test_leggere_la_coda_non_cambia_lo_stato(sistema, demo):
    s = sistema.sintesi(demo)
    sistema.get(f"/sintesi/{s['id']}/coda")
    assert sistema.sintesi(demo)["stato"] == "DA_VERIFICARE"


@pytest.mark.requisito("RF-VER-05", "RF-REV-03")
def test_discordanza_con_le_due_interpretazioni(sistema, demo):
    e = trova(sistema.apri_coda(demo), "lesioni pleuro-parenchimali")
    assert e["priorita"] == 2 and "discordanza V3" in e["motivo"]
    assert e["dato"]["polarita"] == "PRESENTE"
    assert e["dato"]["analizzatore"]["polarita"] == "ASSENTE"
    assert e["dato"]["analizzatore"]["espressione"] == "non si apprezzano"
    assert e["dato"]["testo_frase"].startswith("Non si apprezzano")


@pytest.mark.requisito("RF-REV-04", "RF-AUD-01")
@pytest.mark.parametrize("decisione", ["CONFERMO", "NON_PERTINENTE"])
def test_decisione_e_voce_di_audit(sistema, demo, decisione):
    e = sistema.apri_coda(demo)["elementi"][0]
    fatto = sistema.decidi(e, decisione, fonte_aperta=False, durata_sec=12)
    assert fatto["decisione"] == decisione and fatto["deciso_da"] == "medico.reparto"
    (v,) = sistema.get("/audit", sistema.responsabile, azione="DECISIONE")["voci"]
    assert v["utente"] == "medico.reparto" and e["id"] in v["oggetto"] and v["istante"]
    assert v["dettagli"] == f"decisione: {decisione}; fonte non aperta; durata: 12 s"
    assert any("potassio 6,8" in r for r in sistema.righe(demo)) == (decisione == "CONFERMO")


@pytest.mark.requisito("RF-REV-04")
def test_non_si_decide_prima_di_aprire_la_coda(sistema, demo):
    e = sistema.get(f"/sintesi/{sistema.sintesi(demo)['id']}/coda")["elementi"][0]
    sistema.decidi(e, stato=409)


@pytest.mark.requisito("RF-REV-05")
def test_nessun_endpoint_decide_piu_elementi(sistema):
    from app.main import app

    schema = app.openapi()
    che_scrivono = [p for p, m in schema["paths"].items() if {"patch", "put", "delete"} & set(m)]
    assert che_scrivono == ["/utenti/{utente_id}", "/anagrafica/{paziente_id}", "/elementi/{elemento_id}"]
    assert "array" not in str(schema["components"]["schemas"]["RichiestaDecisione"])


@pytest.mark.requisito("RF-REV-06")
def test_correzione_di_un_reperto(sistema, demo):
    e = trova(sistema.apri_coda(demo), "lesioni pleuro-parenchimali")
    assert any(r.startswith("Presente: lesioni pleuro") for r in sistema.righe(demo))
    corretto = {"entita": "lesioni pleuro-parenchimali", "polarita": "ASSENTE", "certezza": "CERTO"}
    nuovo = sistema.decidi(e, "CORREGGO", reperto=corretto)["dato_medico"]
    riga = next(r for r in sistema.sintesi(demo)["righe"] if "lesioni pleuro" in r["testo"])
    assert riga["testo"].startswith("Assente:") and riga["dati"][0]["origine"] == "MEDICO"
    originale = sistema.get(f"/dati/{nuovo['id']}")["originale"]
    assert (
        originale["id"] == e["dato"]["id"]
        and originale["polarita"] == "PRESENTE"
        and originale["stato"] == "SOSTITUITO"
    )
    sistema.decidi(e, "CONFERMO")  # il medico cambia idea: torna il dato originale
    assert any(r.startswith("Presente: lesioni pleuro") for r in sistema.righe(demo))


@pytest.mark.requisito("RF-REV-06")
def test_correzione_di_un_valore(sistema, demo):
    e = sistema.apri_coda(demo)["elementi"][0]
    corretto = {"parametro": "Potassio", "valore": "4.8", "unita": "mmol/L", "range_min": "3.5", "range_max": "5.0"}
    nuovo = sistema.decidi(e, "CORREGGO", valore=corretto)["dato_medico"]
    assert nuovo["regole"] == [] and nuovo["fuori_intervallo"] is False
    assert not any("potassio 6,8" in r or r.startswith("Critico") for r in sistema.righe(demo))
    sistema.decidi(e, "CORREGGO", stato=422)
    sistema.decidi(e, "CORREGGO", stato=422, reperto=REPERTO)


@pytest.mark.requisito("RF-REV-07")
def test_aggiunta_di_un_reperto_a_una_frase_non_coperta(sistema, demo):
    e = trova(sistema.apri_coda(demo), "Versamento pleurico sinistro di entità lieve")
    assert e["tipo"] == "FRASE" and e["priorita"] == 3
    fatto = sistema.decidi(e, "CORREGGO", reperto=REPERTO)
    assert fatto["frase"]["copertura"] == "COPERTA" and fatto["dato_medico"]["frase_id"] == e["frase"]["id"]
    riga = next(
        r for r in sistema.sintesi(demo)["righe"] if r["testo"].startswith("Presente: versamento pleurico, sinistra")
    )
    assert riga["dati"][0]["origine"] == "MEDICO"


@pytest.mark.requisito("RF-REV-07", "RF-LAB-02")
def test_aggiunta_di_un_valore_da_una_riga_illeggibile(sistema):
    p = sistema.paziente("Gialli")
    sistema.importa(p, [referto("paziente-04", "02")])
    (e,) = sistema.apri_coda(p)["elementi"]
    piastrine = {
        "parametro": "Piastrine",
        "valore": "12",
        "unita": "10^3/µL",
        "range_min": "150",
        "range_max": "400",
        "riga": 2,
    }
    nuovo = sistema.decidi(e, "CORREGGO", valore=piastrine)["dato_medico"]
    assert nuovo["riga"] == 2 and nuovo["regole"][0]["codice"] == "LAB-PLT-01"
    assert sistema.righe(p)[0].startswith("Critico: piastrine 12")


@pytest.mark.requisito("RF-REV-08", "RF-SIN-04", "RF-SIN-05", "RF-AUD-02")
def test_conferma_e_copia(sistema, demo):
    coda = sistema.apri_coda(demo)
    ultimo = coda["elementi"].pop()
    for e in coda["elementi"]:
        sistema.decidi(e)
    rifiuto = sistema.post(f"/sintesi/{coda['id']}/conferma", stato=409)
    assert [m["id"] for m in rifiuto["elementi_mancanti"]] == [ultimo["id"]]
    sistema.get(f"/sintesi/{coda['id']}/testo", stato=409)
    sistema.decidi(ultimo)
    s = sistema.post(f"/sintesi/{coda['id']}/conferma")
    assert s["stato"] == "VERIFICATA" and s["verificata_da"] == "medico.reparto" and s["verificata_il"]
    testo = sistema.get(f"/sintesi/{coda['id']}/testo")["testo"]
    assert all(riga in testo for riga in sistema.righe(demo))
    sistema.decidi(ultimo, stato=409)


@pytest.mark.requisito("RNF-AFF-03")
def test_due_conferme_simultanee(sistema, demo):
    ident = sistema.decidi_tutti(demo)
    with ThreadPoolExecutor(8) as g:
        esiti = list(
            g.map(lambda _: sistema.c.post(f"/sintesi/{ident}/conferma", headers=sistema.medico).status_code, range(8))
        )
    assert sorted(esiti) == [200] + [409] * 7
    assert sistema.get("/audit", sistema.responsabile, azione="CONFERMA_SINTESI")["totale"] == 1


@pytest.mark.requisito("RF-REV-09")
def test_scarto_solo_con_motivo(sistema, demo):
    ident = sistema.apri_coda(demo)["id"]
    for corpo in ({}, {"motivo": ""}, {"motivo": "   "}):
        sistema.post(f"/sintesi/{ident}/scarta", corpo, stato=422)
    s = sistema.post(f"/sintesi/{ident}/scarta", {"motivo": "troppi dati mancanti"})
    assert s["stato"] == "SCARTATA" and s["motivo_scarto"] == "troppi dati mancanti"
    assert "troppi dati" in sistema.get("/audit", sistema.responsabile, azione="SCARTO_SINTESI")["voci"][0]["dettagli"]


@pytest.mark.requisito("RF-SIN-06")
def test_un_nuovo_referto_rende_obsoleta_la_sintesi(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [referto("paziente-01", "05"), referto("paziente-01", "06")])
    verificata = sistema.decidi_tutti(p)
    sistema.post(f"/sintesi/{verificata}/conferma")
    sistema.importa(p, [referto("paziente-01", "01")])
    in_verifica = sistema.apri_coda(p)
    assert sistema.get(f"/sintesi/{verificata}/coda")["stato"] == "OBSOLETA" and in_verifica["id"] != verificata
    sistema.get(f"/sintesi/{verificata}/testo", stato=409)
    prima = sistema.get("/audit", sistema.responsabile, azione="DECISIONE")["totale"]
    for e in in_verifica["elementi"][:2]:
        sistema.decidi(e)
    sistema.importa(p, [referto("paziente-01", "03")])
    assert sistema.get(f"/sintesi/{in_verifica['id']}/coda")["stato"] == "OBSOLETA"
    assert sistema.sintesi(p)["stato"] == "DA_VERIFICARE"
    assert sistema.get("/audit", sistema.responsabile, azione="DECISIONE")["totale"] == prima + 2
    sistema.post(f"/sintesi/{in_verifica['id']}/conferma", stato=409)


@pytest.mark.requisito("RF-AUD-04")
def test_indicatori(sistema, demo):
    vuoti = sistema.get("/indicatori", sistema.responsabile)
    assert vuoti["decisioni"] == 0 and vuoti["quota_senza_fonte"] is None
    a, b, c, d = sistema.apri_coda(demo)["elementi"][:4]
    sistema.decidi(a, fonte_aperta=False, durata_sec=2)
    sistema.decidi(b, fonte_aperta=True, durata_sec=10)
    sistema.decidi(c, fonte_aperta=True, durata_sec=20)
    e = trova(sistema.apri_coda(demo), "lesioni pleuro") if d["tipo"] != "DATO" or d["dato"]["tipo"] != "REPERTO" else d
    corretto = {"entita": e["dato"]["entita"], "polarita": "ASSENTE", "certezza": "CERTO"}
    sistema.decidi(e, "CORREGGO", fonte_aperta=True, durata_sec=40, reperto=corretto)
    i = sistema.get("/indicatori", sistema.responsabile)
    decisi = [x for x in sistema.apri_coda(demo)["elementi"] if x["decisione"]]
    durate = sorted(x["durata_sec"] for x in decisi)
    mediana = (durate[len(durate) // 2] + durate[(len(durate) - 1) // 2]) / 2
    assert i["decisioni"] == len(decisi) and i["durata_mediana_sec"] == mediana
    assert i["quota_correzioni"] == 1 / len(decisi)
    assert i["quota_senza_fonte"] == sum(not x["fonte_aperta"] for x in decisi) / len(decisi)
    assert sistema.get("/indicatori", sistema.responsabile, al="2020-01-01")["decisioni"] == 0


@pytest.mark.requisito("RF-CON-02", "RF-CON-03")
def test_ogni_riga_della_sintesi_porta_alla_sua_fonte(sistema, demo):
    for riga in sistema.sintesi(demo)["righe"]:
        assert riga["dati"]
        for d in riga["dati"]:
            fonte = sistema.get(f"/referti/{d['referto']['id']}")
            if d["tipo"] == "REPERTO":
                assert any(f["numero"] == d["frase"] for f in fonte["frasi"])
            else:
                celle = next(x["celle"] for x in fonte["tabella"]["righe"] if x["riga"] == d["riga"])
                assert d["parametro"] in celle


@pytest.mark.requisito("RF-CON-04")
def test_andamento_della_creatinina(sistema, demo):
    a = sistema.get(f"/pazienti/{demo}/andamento", loinc="2160-0")
    assert [(v["referto"]["data_esame"], v["valore"], v["unita"]) for v in a["valori"]] == [
        ("2026-11-10", "1.0", "mg/dL"),
        ("2026-11-13", "1.6", "mg/dL"),
        ("2026-11-14", "2.5", "mg/dL"),
    ]
    creatinina = next(p for p in sistema.get(f"/pazienti/{demo}/parametri") if p["loinc"] == "2160-0")
    assert (creatinina["nome"], creatinina["misure"], creatinina["serie"]) == ("Creatinina", 3, ["1.0", "1.6", "2.5"])
    assert creatinina["ultimo"]["valore"] == "2.5"


@pytest.mark.requisito("RF-CON-05")
def test_elenco_dei_follow_up(sistema, demo):
    elenco = sistema.get(f"/pazienti/{demo}/follow-up")
    f = next(x for x in elenco if x["follow_up"] == "controllo a 12 mesi")
    assert f["referto"]["data_esame"] == "2026-11-15" and "si consiglia controllo a 12 mesi" in f["testo_frase"]


REGOLA = {
    "codice": "LAB-K-02",
    "loinc": "2823-3",
    "unita": "mmol/L",
    "livello": "CRITICO",
    "sotto": "2.8",
    "sopra": "7.0",
    "fonte": "prova",
}


@pytest.mark.requisito("RF-GRA-06", "RF-GRA-07", "RF-GRA-08")
def test_ciclo_di_una_regola(sistema):
    r = sistema
    r.post("/regole", REGOLA | {"sopra": "alta"}, r.responsabile, 422)
    r.post("/regole", REGOLA | {"sotto": None, "sopra": None}, r.responsabile, 422)
    r.post("/regole", REGOLA | {"unita": "mg/dL"}, r.responsabile, 422)
    proposta = r.post("/regole", REGOLA, r.responsabile, 201)
    assert (
        proposta["versione"] == "1.2"
        and proposta["stato"] == "PROPOSTA"
        and proposta["proposta_da"] == "responsabile.laboratorio"
    )
    p = r.paziente("Rossi")
    r.importa(p, [referto("paziente-01", "05")])
    assert "regola LAB-K-02 v1.1" in r.righe(p)[0]  # la proposta non si applica
    approvata = r.post(f"/regole/{proposta['id']}/approva", ruolo=r.responsabile)
    assert approvata["approvata_da"] == "responsabile.laboratorio" and approvata["approvata_il"]
    r.post(f"/regole/{proposta['id']}/approva", ruolo=r.responsabile, stato=409)
    r.importa(p, [referto("paziente-01", "03")])
    assert not any(x.startswith("Critico") for x in r.righe(p))  # con la versione 1.2 la soglia è 7,0
    versioni = [x for x in r.get("/regole", r.responsabile) if x["codice"] == "LAB-K-02"]
    assert [(x["versione"], x["sopra"]) for x in versioni] == [("1.2", "7.0"), ("1.1", "6.2")]
    assert r.get("/audit", r.responsabile, azione="APPROVAZIONE_REGOLA")["totale"] == 1


@pytest.mark.requisito("RF-GRA-08")
def test_una_regola_approvata_e_immutabile_nel_database(sistema):
    from sqlalchemy import text
    from sqlalchemy.exc import DBAPIError

    from app.persistenza.base import fabbrica_sessioni

    with fabbrica_sessioni()() as s, pytest.raises(DBAPIError, match="nuova versione"):
        s.execute(text("UPDATE regola_gravita SET sopra = 9"))


@pytest.mark.requisito("RF-SIN-07", "RF-SIN-08")
def test_sintesi_discorsiva(sistema, demo):
    ident = sistema.sintesi(demo)["id"]
    assert sistema.sintesi(demo)["modelli"] == {"estrazione": ["risposte-registrate"], "discorsiva": None}
    frasi = sistema.post(f"/sintesi/{ident}/discorsiva")
    assert sistema.sintesi(demo)["modelli"]["discorsiva"] == "risposte-registrate"
    strutturate = sistema.righe(demo)
    assert frasi and all(f["dati"] for f in frasi)
    scartate = [f for f in frasi if f["scartata"]]
    assert any("S3" in f["controlli_falliti"] for f in scartate)
    assert all(f["testo"] in strutturate for f in scartate)  # al loro posto c'è la riga strutturata
    assert any(not f["scartata"] for f in frasi)
    sistema.decidi(sistema.apri_coda(demo)["elementi"][0], "NON_PERTINENTE")
    assert sistema.sintesi(demo)["discorsiva"] == []  # dopo una decisione va richiesta di nuovo


@pytest.mark.requisito("RNF-SEC-07")
def test_ogni_riga_si_ricostruisce_dai_dati_conservati(sistema):
    """Le righe della sintesi si ottengono di nuovo dai soli dati e decisioni nel database."""
    from sqlalchemy import select

    from app.dominio.composizione import componi
    from app.persistenza.base import fabbrica_sessioni
    from app.persistenza.modelli import Sintesi
    from app.servizi.composizione import Fascicolo, classifica_valori

    for cognome, cartella in (("Rossi", "paziente-01"), ("Verdi", "paziente-02"), ("Bianchi", "paziente-03")):
        sistema.decidi_tutti(sistema.fascicolo(cognome, cartella))
    with fabbrica_sessioni()() as s:
        for x in s.scalars(select(Sintesi)):
            f = Fascicolo(s, x.paziente_id)
            decisi = {e.dato_id for e in x.coda if e.dato_id and e.decisione != "NON_PERTINENTE"}
            classifica_valori(s, f)
            assert [r.testo for r in componi(f.valori, f.reperti, decisi)] == [r.testo for r in x.righe]


@pytest.mark.requisito("RF-VER-01", "RF-VER-02", "RF-VER-04", "RF-COP-01")
def test_gli_errori_inseriti_finiscono_tutti_in_coda(sistema):
    """Gli errori di dati-test/errori-inseriti.yaml sono intercettati dal controllo previsto."""
    import yaml

    from test.conftest import RADICE

    attesi = yaml.safe_load((RADICE / "dati-test/errori-inseriti.yaml").read_text("utf-8"))
    code = {
        c: sistema.apri_coda(sistema.fascicolo(n, c))["elementi"]
        for n, c in (("Rossi", "paziente-01"), ("Verdi", "paziente-02"), ("Bianchi", "paziente-03"))
    }
    provati = 0
    for nome, errori in attesi.items():
        cartella, file = nome.split("/")
        for errore in errori:
            in_coda = [e for e in code[cartella] if e["referto"]["nome_file"] == file]
            if errore.get("ometti"):
                assert any(e["frase"] and e["frase"]["numero"] == errore["frase"] for e in in_coda), errore
            else:
                e = next(
                    x
                    for x in in_coda
                    if x["dato"] and x["dato"]["entita"] == errore["entita"] and x["dato"]["frase"] == errore["frase"]
                )
                assert errore["atteso"] in e["motivo"], errore
            provati += 1
    assert provati == 10

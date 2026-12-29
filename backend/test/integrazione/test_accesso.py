"""Accesso, ruoli, sessione e registro di audit."""

import re
from datetime import timedelta

import jwt
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.impostazioni import impostazioni
from app.main import app
from app.persistenza.base import fabbrica_sessioni
from app.persistenza.modelli import adesso
from test.conftest import referto

ZERO = "00000000-0000-0000-0000-000000000000"
PUBBLICI = {"/auth/login", "/salute"}
RUOLI_DEL_PERCORSO = [  # il primo che corrisponde
    (r"^/auth/", ("medico", "responsabile", "amministratore")),
    (r"^/utenti", ("amministratore",)),
    (r"^/(regole|audit|indicatori)", ("responsabile",)),
    (r"^/anagrafica", ("medico", "amministratore")),
    (r"^/", ("medico",)),
]


def endpoint():
    """Tutti gli endpoint dichiarati, letti dalla specifica OpenAPI: un endpoint nuovo viene provato da solo."""
    for percorso, metodi in app.openapi()["paths"].items():
        if percorso not in PUBBLICI:
            ruoli = next(r for schema, r in RUOLI_DEL_PERCORSO if re.match(schema, percorso))
            for metodo in metodi:
                yield metodo.upper(), re.sub(r"\{\w+\}", ZERO, percorso), ruoli


@pytest.mark.requisito("RF-AUT-01")
def test_senza_accesso_ogni_endpoint_e_rifiutato(sistema):
    for metodo, url, _ in endpoint():
        assert sistema.c.request(metodo, url).status_code == 401, (metodo, url)


@pytest.mark.requisito("RF-AUT-02", "RNF-SEC-04")
def test_ogni_coppia_ruolo_funzione_non_ammessa_e_rifiutata(sistema):
    provate = 0
    for metodo, url, ammessi in endpoint():
        for ruolo in ("medico", "responsabile", "amministratore"):
            if ruolo not in ammessi:
                r = sistema.c.request(metodo, url, headers=getattr(sistema, ruolo))
                assert r.status_code == 403, (metodo, url, ruolo, r.status_code)
                provate += 1
    assert provate > 40


@pytest.mark.requisito("RF-AUT-01")
def test_credenziali_errate(sistema):
    for u, p in (("medico.reparto", "sbagliata"), ("inesistente", "password-di-prova")):
        assert sistema.c.post("/auth/login", json={"username": u, "password": p}).status_code == 401


@pytest.mark.requisito("RNF-SEC-03")
def test_token_emesso_da_31_minuti(sistema):
    segreto = impostazioni().jwt_segreto
    dati = jwt.decode(sistema.medico["Authorization"][7:], segreto, ["HS256"])
    assert dati["exp"] - dati["iat"] == 30 * 60
    vecchio = dati | {"iat": adesso() - timedelta(minutes=31), "exp": adesso() - timedelta(minutes=1)}
    sistema.get("/pazienti", {"Authorization": f"Bearer {jwt.encode(vecchio, segreto, 'HS256')}"}, stato=401)
    falso = jwt.encode(dati, "un-altro-segreto-lungo-almeno-32-caratteri", "HS256")
    sistema.get("/pazienti", {"Authorization": f"Bearer {falso}"}, stato=401)


@pytest.mark.requisito("RF-AUT-03", "RNF-SEC-01", "RF-AUD-02")
def test_creazione_account(sistema, proprietario):
    nuovo = {"username": "medico.due", "password": "una-password-lunga"}
    sistema.post("/utenti", nuovo, sistema.amministratore, 422)
    sistema.post("/utenti", nuovo | {"ruolo": "MEDICO"}, sistema.amministratore, 201)
    token = sistema.accedi("medico.due", "una-password-lunga")
    sistema.get("/pazienti", token)
    sistema.get("/audit", token, stato=403)
    hash_salvati = proprietario.execute(text("SELECT password_hash FROM utente")).scalars().all()
    assert len(hash_salvati) == 4 and all(re.fullmatch(r"\$2b\$\d\d\$.{53}", h) for h in hash_salvati)


@pytest.mark.requisito("RF-PAZ-01")
def test_nuovo_paziente(sistema):
    dati = {
        "nome": "Sara",
        "cognome": "D'Ambrosio Blu",
        "codice_fiscale": "dmbsra80a41x123a",
        "data_nascita": "1980-01-01",
    }
    sistema.post("/anagrafica", dati, sistema.responsabile, 403)
    creato = sistema.post("/anagrafica", dati, sistema.medico, 201)
    assert creato["codice_fiscale"] == "DMBSRA80A41X123A"
    assert "già" in sistema.post("/anagrafica", dati, sistema.amministratore, 409)["detail"]
    sistema.post("/anagrafica", dati | {"codice_fiscale": "BLUSRA80A41X456B"}, sistema.amministratore, 201)

    # il medico lo trova nell'elenco con il fascicolo vuoto e può importare subito
    voce = next(p for p in sistema.get("/pazienti") if p["id"] == creato["id"])
    assert voce["referti"] == 0 and voce["stato_sintesi"] is None
    csv = (
        "Laboratorio;Laboratorio Alfa\nPaziente;Sara D'Ambrosio Blu\nCodice fiscale;DMBSRA80A41X123A\n"
        "Data prelievo;20/12/2026\n\nEsame;Risultato;Unità;Intervallo di riferimento;Indicatore\n"
        "Potassio;6,9;mmol/L;3,5 - 5,0;H\n"
    )
    sistema.importa(creato["id"], [("lab.csv", csv.encode())])
    assert sistema.righe(creato["id"]) == ["Critico: potassio 6,9 mmol/L (20/12/2026), regola LAB-K-02 v1.1"]

    # l'amministratore vede solo l'anagrafica
    anagrafica = sistema.get("/anagrafica", sistema.amministratore)
    assert len(anagrafica) == 7
    assert set(anagrafica[0]) == {"id", "nome", "cognome", "codice_fiscale", "data_nascita"}
    sistema.get(f"/pazienti/{creato['id']}", sistema.amministratore, stato=403)

    voci = sistema.get("/audit", sistema.responsabile, azione="CREAZIONE_PAZIENTE")["voci"]
    assert sorted(v["utente"] for v in voci) == ["amministratore", "medico.reparto"]


@pytest.mark.requisito("RF-PAZ-01")
@pytest.mark.parametrize(
    "errato",
    [
        {"nome": ""},
        {"cognome": "Rossi2"},
        {"codice_fiscale": "BLUSRA80"},
        {"codice_fiscale": "BLUSRA80Z41X000A"},
        {"data_nascita": "2999-01-01"},
        {"data_nascita": "1980-02-30"},
        {"data_nascita": "1980-01-02"},  # non è quella scritta nel codice fiscale
        {"referti": 3},
    ],
)
def test_nuovo_paziente_con_dati_errati(sistema, errato):
    dati = {"nome": "Sara", "cognome": "Blu", "codice_fiscale": "BLUSRA80A41X000A", "data_nascita": "1980-01-01"}
    sistema.post("/anagrafica", dati | errato, sistema.medico, 422)
    assert len(sistema.get("/pazienti")) == 5


@pytest.mark.requisito("RF-AUT-04")
def test_disattivazione_conserva_le_voci(sistema):
    medico = next(u for u in sistema.get("/utenti", sistema.amministratore) if u["username"] == "medico.reparto")
    r = sistema.c.patch(f"/utenti/{medico['id']}", json={"attivo": False}, headers=sistema.amministratore)
    assert r.status_code == 200
    assert (
        sistema.c.post("/auth/login", json={"username": "medico.reparto", "password": "password-di-prova"}).status_code
        == 401
    )
    sistema.get("/pazienti", stato=401)  # anche il token già emesso smette di valere
    assert sistema.get("/audit", sistema.responsabile, utente="medico.reparto", azione="ACCESSO")["totale"] == 1


@pytest.mark.requisito("RNF-SEC-06")
@pytest.mark.parametrize(
    "comando",
    ["UPDATE audit SET azione = 'X'", "DELETE FROM audit", "TRUNCATE audit", "ALTER TABLE audit DISABLE TRIGGER ALL"],
)
def test_il_registro_non_si_modifica_con_le_credenziali_applicative(sistema, comando):
    with fabbrica_sessioni()() as s, pytest.raises(DBAPIError):
        s.execute(text(comando))


@pytest.mark.requisito("RNF-SEC-06")
def test_nemmeno_il_proprietario_modifica_il_registro(sistema, proprietario):
    with pytest.raises(DBAPIError, match="sola aggiunta"):
        proprietario.execute(text("DELETE FROM audit"))
    assert not [m for m, url, _ in endpoint() if url.startswith("/audit") and m != "GET"]


@pytest.mark.requisito("RF-AUD-02", "RF-AUD-03")
def test_registro_e_filtri(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    sistema.post(f"/sintesi/{sistema.decidi_tutti(p)}/conferma")
    utente = sistema.post(
        "/utenti",
        {"username": "nuovo", "password": "una-password-lunga", "ruolo": "MEDICO"},
        sistema.amministratore,
        201,
    )
    sistema.c.patch(f"/utenti/{utente['id']}", json={"attivo": False}, headers=sistema.amministratore)
    voci = sistema.get("/audit", sistema.responsabile, quante=200)["voci"]
    assert {"ACCESSO", "IMPORT", "DECISIONE", "CONFERMA_SINTESI", "CREAZIONE_ACCOUNT", "DISATTIVAZIONE_ACCOUNT"} <= {
        v["azione"] for v in voci
    }
    assert all(v["utente"] and v["oggetto"] and v["istante"] for v in voci)
    filtrate = sistema.get("/audit", sistema.responsabile, utente="amministratore", azione="ACCESSO")["voci"]
    assert [(v["utente"], v["azione"]) for v in filtrate] == [("amministratore", "ACCESSO")]
    assert sistema.get("/audit", sistema.responsabile, al="2020-01-01")["totale"] == 0


@pytest.mark.requisito("RNF-SEC-05")
def test_nessun_endpoint_modifica_gli_originali(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    sistema.post(f"/sintesi/{sistema.decidi_tutti(p)}/conferma")
    for r in sistema.get(f"/pazienti/{p}")["referti"]:
        scaricato = sistema.c.get(f"/referti/{r['id']}/originale", headers=sistema.medico).content
        assert scaricato == referto("paziente-01", r["nome_file"]).read_bytes()
    with fabbrica_sessioni()() as s, pytest.raises(DBAPIError, match="non si possono modificare"):
        s.execute(text("UPDATE referto SET sha256 = repeat('0', 64)"))
    assert not [url for m, url, _ in endpoint() if url.startswith("/referti") and m != "GET"]


# ------------------------------------------------------------------ modifica ed eliminazione di un paziente
SARA = {"nome": "Sara", "cognome": "Blu", "codice_fiscale": "BLUSRA80A41X000A", "data_nascita": "1980-01-01"}


def _potassio(codice="BLUSRA80A41X000A", nome="Sara Blu", valore="6,9") -> bytes:
    testa = f"Laboratorio;Laboratorio Alfa\nPaziente;{nome}\nData prelievo;10/11/2026\n"
    testa += f"Codice fiscale;{codice}\n" if codice else ""
    return (
        testa + f"\nEsame;Risultato;Unità;Intervallo di riferimento;Indicatore\nPotassio;{valore};mmol/L;3,5 - 5,0;H\n"
    ).encode()


@pytest.mark.requisito("RF-PAZ-02")
def test_modifica_dei_dati_di_un_paziente(sistema):
    p = sistema.post("/anagrafica", SARA, stato=201)["id"]

    def cambia(stato=200, chi=None, **campi):
        r = sistema.c.patch(f"/anagrafica/{p}", headers=chi or sistema.medico, json=SARA | campi)
        assert r.status_code == stato, r.text
        return r.json()

    assert cambia(cognome="Blunda", chi=sistema.amministratore)["cognome"] == "Blunda"
    cambia(403, chi=sistema.responsabile)
    cambia(422, data_nascita="1981-01-01")  # non corrisponde al codice fiscale
    cambia(409, codice_fiscale="RSSMRA58E14X000T", data_nascita="1958-05-14")  # è di un altro paziente
    voci = sistema.get("/audit", sistema.responsabile, azione="MODIFICA_PAZIENTE")["voci"]
    assert [v["dettagli"] for v in voci] == ["modificati: cognome"]


@pytest.mark.requisito("RF-PAZ-02", "RF-IMP-07")
def test_dopo_la_modifica_i_referti_si_ricontrollano(sistema):
    p = sistema.post("/anagrafica", SARA | {"codice_fiscale": "BLUSRA80A41X000B"}, stato=201)["id"]
    sistema.importa(p, [("sara.csv", _potassio()), ("anonimo.csv", _potassio(None, "Sara Blu", "6,8"))])

    def stati():
        return {r["nome_file"]: r["stato"] for r in sistema.get(f"/pazienti/{p}")["referti"]}

    def cambia(**campi):
        return sistema.c.patch(f"/anagrafica/{p}", headers=sistema.medico, json=SARA | campi)

    assert stati() == {"sara.csv": "NON_INTERPRETATO", "anonimo.csv": "COMPLETATA"}
    assert cambia().status_code == 200  # corretto l'errore di battitura, il referto si legge
    assert stati() == {"sara.csv": "COMPLETATA", "anonimo.csv": "COMPLETATA"}
    prima = sistema.sintesi(p)["id"]
    # un codice che smentisce un referto già letto non si può mettere
    r = cambia(codice_fiscale="BLUSRA80A41X000Z")
    assert r.status_code == 409 and "sara.csv" in r.json()["detail"] and "anonimo.csv" not in r.json()["detail"]
    assert sistema.sintesi(p)["id"] == prima
    # il referto anonimo ha solo il nome: con un altro cognome non sarebbe più di questo paziente
    assert "anonimo.csv" in cambia(cognome="Verdi").json()["detail"]
    referto = next(x for x in sistema.get(f"/pazienti/{p}")["referti"] if x["nome_file"] == "anonimo.csv")
    sistema.post(f"/pazienti/{p}/referti/{referto['id']}/esclusione", {"motivo": "prova"}, stato=202)
    assert cambia(cognome="Verdi").status_code == 200
    motivi = [e["motivo"] for e in sistema.apri_coda(p)["elementi"] if e["tipo"] == "REFERTO"]
    assert motivi == ["il nome nel referto non corrisponde all'anagrafica del paziente"]
    # e ripristinarlo ora metterebbe nel fascicolo il referto di un altro
    sistema.post(f"/pazienti/{p}/referti/{referto['id']}/ripristino", stato=409)


@pytest.mark.requisito("RF-PAZ-03", "RNF-SEC-05")
def test_eliminare_e_ripristinare_un_paziente(sistema):
    p = sistema.post("/anagrafica", SARA, stato=201)["id"]
    sistema.importa(p, [("sara.csv", _potassio())])
    sintesi = sistema.decidi_tutti(p)
    (referto,) = sistema.get(f"/pazienti/{p}")["referti"]
    dato = sistema.sintesi(p)["righe"][0]["dati"][0]["id"]
    sistema.post(f"/anagrafica/{p}/eliminazione", {"motivo": " "}, stato=422)
    sistema.post(f"/anagrafica/{p}/eliminazione", {"motivo": "prova"}, ruolo=sistema.responsabile, stato=403)
    r = sistema.c.post(f"/anagrafica/{p}/eliminazione", headers=sistema.medico, json={"motivo": "inserito per errore"})
    assert r.status_code == 200
    for indirizzo in (
        f"/pazienti/{p}",
        f"/pazienti/{p}/sintesi",
        f"/pazienti/{p}/follow-up",
        f"/referti/{referto['id']}",
        f"/referti/{referto['id']}/originale",
        f"/dati/{dato}",
        f"/sintesi/{sintesi}/coda",
        f"/elaborazioni/{sintesi}",
    ):
        sistema.get(indirizzo, stato=404)
    sistema.post(f"/sintesi/{sintesi}/conferma", stato=404)
    sistema.post(f"/anagrafica/{p}/eliminazione", {"motivo": "di nuovo"}, stato=404)
    assert "Blu" not in [x["cognome"] for x in sistema.get("/pazienti") + sistema.get("/anagrafica")]
    assert "si può ripristinare" in sistema.post("/anagrafica", SARA, stato=409)["detail"]
    (fuori,) = sistema.get("/anagrafica/eliminati", sistema.amministratore)
    assert (fuori["cognome"], fuori["motivo"]) == ("Blu", "inserito per errore")
    sistema.post(f"/anagrafica/{p}/ripristino", ruolo=sistema.amministratore)
    sistema.post(f"/anagrafica/{p}/ripristino", stato=409)
    assert sistema.righe(p) and sistema.get("/anagrafica/eliminati") == []
    sistema.post(f"/sintesi/{sintesi}/conferma")  # le decisioni prese prima ci sono ancora
    azioni = {v["azione"] for v in sistema.get("/audit", sistema.responsabile, quante=200)["voci"]}
    assert {"ELIMINAZIONE_PAZIENTE", "RIPRISTINO_PAZIENTE"} <= azioni


@pytest.mark.requisito("RF-PAZ-02")
def test_un_paziente_dimostrativo_modificato_non_ricompare(sistema):
    from app.persistenza.base import fabbrica_sessioni
    from app.servizi import seme

    p = sistema.paziente("Neri")
    dati = next(x for x in sistema.get("/anagrafica") if x["id"] == p)
    nuovi = {c: dati[c] for c in ("nome", "cognome", "data_nascita")} | {
        "codice_fiscale": dati["codice_fiscale"][:-1] + ("A" if dati["codice_fiscale"][-1] != "A" else "B")
    }
    assert sistema.c.patch(f"/anagrafica/{p}", headers=sistema.medico, json=nuovi).status_code == 200
    quanti = len(sistema.get("/anagrafica"))
    with fabbrica_sessioni()() as s:
        seme.prepara(s)
    assert len(sistema.get("/anagrafica")) == quanti

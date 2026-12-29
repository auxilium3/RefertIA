"""Casi limite emersi dallo stress test: accessi, file rovinati, doppioni, decisioni ripetute, regole sbagliate."""

import json
from concurrent.futures import ThreadPoolExecutor

import jwt
import pytest
from sqlalchemy.exc import OperationalError

from app.impostazioni import impostazioni
from app.servizi import tentativi
from test.conftest import referto


def laboratorio(*righe: str, data="10/11/2026", codice="RSSMRA58E14X000T", nome="Mario Rossi") -> bytes:
    testa = [f"Laboratorio;Laboratorio Alfa\nPaziente;{nome}", f"Data prelievo;{data}"]
    if codice:
        testa.append(f"Codice fiscale;{codice}")
    titoli = "Esame;Risultato;Unità;Intervallo di riferimento;Indicatore"
    return "\n".join([*testa, "", titoli, *righe]).encode()


POTASSIO = "Potassio;6,9;mmol/L;3,5 - 5,0;H"


# ------------------------------------------------------------------ accessi
@pytest.mark.requisito("RF-AUT-06")
def test_dopo_cinque_errori_si_aspetta(sistema, monkeypatch):
    def prova(password, nome="medico.reparto"):
        return sistema.c.post("/auth/login", json={"username": nome, "password": password})

    assert [prova("sbagliata").status_code for _ in range(5)] == [401] * 5
    bloccato = prova("password-di-prova")
    assert bloccato.status_code == 429 and 0 < int(bloccato.headers["Retry-After"]) <= 60
    assert prova("password-di-prova", "amministratore").status_code == 200  # gli altri account restano liberi
    dopo = tentativi.monotonic() + 61
    monkeypatch.setattr(tentativi, "monotonic", lambda: dopo)
    assert prova("password-di-prova").status_code == 200
    voci = sistema.get("/audit", sistema.responsabile, azione="ACCESSO_RIFIUTATO")
    assert voci["totale"] == 5 and voci["voci"][0]["dettagli"] == "password sbagliata"


@pytest.mark.requisito("RF-AUT-06")
def test_le_prove_a_raffica_non_superano_il_limite(sistema):
    def prova(i):
        corpo = {"username": "medico.reparto", "password": f"sbagliata{i}"}
        return sistema.c.post("/auth/login", json=corpo).status_code

    with ThreadPoolExecutor(12) as gruppo:
        assert sorted(gruppo.map(prova, range(12))) == [401] * 5 + [429] * 7


@pytest.mark.requisito("RF-AUT-06")
def test_un_accesso_riuscito_azzera_gli_errori(sistema):
    for _ in range(2):
        for password, atteso in [*[("sbagliata", 401)] * 4, ("password-di-prova", 200)]:
            r = sistema.c.post("/auth/login", json={"username": "Medico.Reparto ", "password": password})
            assert r.status_code == atteso


@pytest.mark.requisito("RF-AUT-05", "RNF-SEC-01")
def test_ognuno_cambia_la_propria_password(sistema):
    corpo = {"attuale": "password-di-prova", "nuova": "tre Civette sul comò"}
    assert "attuale" in sistema.post("/auth/password", corpo | {"attuale": "altra"}, stato=422)["detail"]
    for debole in ("corta", "aaaaaaaaaaaa", "medico.reparto1", "è" * 40, "password-di-prova"):
        sistema.post("/auth/password", corpo | {"nuova": debole}, stato=422)
    segreto = impostazioni().jwt_segreto
    dati = jwt.decode(sistema.medico["Authorization"][7:], segreto, ["HS256"])
    altrove = {"Authorization": f"Bearer {jwt.encode(dati | {'iat': dati['iat'] - 60}, segreto, 'HS256')}"}
    sistema.get("/pazienti", altrove)
    nuovo = sistema.post("/auth/password", corpo)
    sistema.get("/pazienti", altrove, stato=401)  # la sessione aperta prima su un altro computer si chiude
    sistema.get("/pazienti", {"Authorization": f"Bearer {nuovo['token']}"})
    sistema.accedi("medico.reparto", "tre Civette sul comò")


@pytest.mark.requisito("RF-AUT-05")
def test_l_amministratore_reimposta_una_password(sistema):
    account = {u["username"]: u["id"] for u in sistema.get("/utenti", sistema.amministratore)}
    url = "/utenti/{}/password"
    sistema.post(url.format(account["medico.reparto"]), {"password": "nuova-parola-99"}, sistema.amministratore)
    sistema.accedi("medico.reparto", "nuova-parola-99")
    sistema.post(url.format(account["amministratore"]), {"password": "nuova-parola-99"}, sistema.amministratore, 409)
    azioni = [v["azione"] for v in sistema.get("/audit", sistema.responsabile, utente="amministratore")["voci"]]
    assert "NUOVA_PASSWORD" in azioni


@pytest.mark.requisito("RNF-SEC-03")
def test_la_sessione_si_rinnova_solo_se_ancora_valida(sistema):
    nuovo = sistema.post("/auth/rinnovo")
    assert nuovo["scade_tra_minuti"] == 30
    sistema.get("/pazienti", {"Authorization": f"Bearer {nuovo['token']}"})
    sistema.post("/auth/rinnovo", ruolo={"Authorization": "Bearer scaduto"}, stato=401)


@pytest.mark.requisito("RF-AUT-03")
def test_lo_stesso_account_creato_due_volte_insieme(sistema):
    corpo = {"username": "gemello", "password": "una-password-lunga", "ruolo": "MEDICO"}

    def crea(_):
        return sistema.c.post("/utenti", json=corpo, headers=sistema.amministratore).status_code

    with ThreadPoolExecutor(6) as gruppo:
        assert sorted(gruppo.map(crea, range(6))) == [201] + [409] * 5


# ------------------------------------------------------------------ richieste e file rovinati
@pytest.mark.requisito("RNF-PRI-04")
def test_messaggi_in_italiano_e_dati_non_conservati_dal_browser(sistema):
    r = sistema.c.get("/pazienti/non-un-codice", headers=sistema.medico)
    assert r.json()["detail"] == "paziente_id: identificativo non valido"
    assert r.headers["Cache-Control"] == "no-store"
    nullo = sistema.c.post("/auth/login", json={"username": "a\x00", "password": "x"})
    assert nullo.status_code == 422 and "caratteri" in nullo.json()["detail"]


@pytest.mark.requisito("RNF-AFF-02")
def test_un_guasto_del_database_o_del_codice_ha_un_messaggio(sistema, monkeypatch):
    from app.servizi import pazienti

    def guasto(errore):
        def solleva(_):
            raise errore

        monkeypatch.setattr(pazienti, "elenco", solleva)
        return sistema.c.get("/anagrafica", headers=sistema.medico)

    assert guasto(OperationalError("select", {}, Exception("rete"))).status_code == 503
    r = guasto(RuntimeError("Mario Rossi"))
    assert r.status_code == 500 and "Rossi" not in r.text


@pytest.mark.requisito("RF-IMP-02", "RF-LAB-03", "RNF-AFF-02")
def test_i_file_rovinati_non_bloccano_gli_altri_e_si_possono_aprire(sistema):
    p = sistema.paziente("Rossi")
    lungo = "../cartella/" + "a" * 300 + ".csv"
    esito = sistema.importa(
        p,
        [
            ("finto.pdf", b"%PDF-1.4 niente"),
            ("strano.json", b'{"resourceType": "Bundle", "entry": [null]}'),
            ("profondo.json", b"[" * 100_000 + b"]" * 100_000),
            ("vuota.csv", laboratorio()),
            (lungo, laboratorio(POTASSIO)),
        ],
    )
    assert [r["nome"] for r in esito["rifiutati"]] == ["profondo.json"]
    referti = {r["nome_file"]: r for r in sistema.get(f"/pazienti/{p}")["referti"]}
    assert "danneggiato" in referti["finto.pdf"]["dettaglio_stato"]
    assert "struttura" in referti["strano.json"]["dettaglio_stato"]
    assert "nessun risultato" in referti["vuota.csv"]["dettaglio_stato"]
    nome = next(n for n in referti if n.startswith("aaa"))
    assert len(nome) == 255 and nome.endswith("….csv")
    for r in referti.values():
        assert sistema.get(f"/referti/{r['id']}")["id"] == r["id"]
    assert sistema.righe(p) == ["Critico: potassio 6,9 mmol/L (10/11/2026), regola LAB-K-02 v1.1"]


@pytest.mark.requisito("RF-EST-05")
def test_un_referto_lungo_si_invia_a_gruppi_di_frasi(sistema, monkeypatch):
    from app.servizi import elaborazione

    richieste = []

    class Finto:
        def prepara_testo(self, frasi):
            return frasi

        def estrai_reperti(self, frasi):
            richieste.append([f[0] for f in frasi])
            from app.adattatori.servizio_ia import Chiamata, Estrazione, RepertoIA

            reperti = [
                RepertoIA(
                    frase=n, citazione=testo[:-1], entita=testo[:-1], sede=None, polarita="PRESENTE", certezza="CERTO",
                    confronto=None, data_confronto=None, follow_up=None,
                )
                for n, _, testo in frasi
            ]  # fmt: skip
            return Estrazione(reperti=reperti, frasi_non_cliniche=[]), Chiamata("finto", "1", "richiesta", "risposta")

    monkeypatch.setattr(elaborazione, "servizio_ia", Finto)
    testa = "Codice fiscale: RSSMRA58E14X000T\nPaziente: Mario Rossi\nData esame: 12/03/2026\n\nREPERTI\n"
    p = sistema.paziente("Rossi")
    sistema.importa(p, [("lungo.txt", (testa + " ".join(f"Nodulo di {i} mm." for i in range(1, 71))).encode())])
    assert [(g[0], g[-1]) for g in richieste] == [(1, 30), (31, 60), (61, 70)]
    assert len(sistema.righe(p)) == 70


# ------------------------------------------------------------------ identità e doppioni
@pytest.mark.requisito("RF-IMP-07")
def test_dubbi_sull_identita_e_doppioni_finiscono_in_coda(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [("primo.csv", laboratorio(POTASSIO))])
    sistema.importa(p, [("copia.csv", laboratorio(POTASSIO) + b"\n")])
    sistema.importa(p, [("anonimo.csv", laboratorio(POTASSIO, codice=None, data="11/11/2026"))])
    sistema.importa(p, [("altro.csv", laboratorio(POTASSIO, codice=None, nome="Luca Bianchi"))])
    motivi = {
        e["referto"]["nome_file"]: e["motivo"] for e in sistema.apri_coda(p)["elementi"] if e["tipo"] == "REFERTO"
    }
    assert "stesso contenuto di «primo.csv»" in motivi["copia.csv"]
    assert "manca il codice fiscale" in motivi["anonimo.csv"]
    assert "referto non interpretato" in motivi["altro.csv"] and "il nome" in motivi["altro.csv"]
    assert "primo.csv" not in motivi


@pytest.mark.requisito("RF-IMP-07")
def test_lo_stesso_file_presso_due_pazienti(sistema):
    anonimo = laboratorio(POTASSIO, codice=None, nome="")
    rossi, bianchi = sistema.paziente("Rossi"), sistema.paziente("Bianchi")
    sistema.importa(rossi, [("a.csv", anonimo)])
    sistema.importa(bianchi, [("a.csv", anonimo)])
    (motivo,) = [e["motivo"] for e in sistema.apri_coda(bianchi)["elementi"] if e["tipo"] == "REFERTO"]
    assert "fascicolo di un altro paziente" in motivo


# ------------------------------------------------------------------ revisione
@pytest.mark.requisito("RF-REV-10", "RF-REV-04")
def test_la_decisione_precedente_si_vede_ma_va_ripetuta(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    prima = sistema.decidi_tutti(p)
    sistema.post(f"/sintesi/{prima}/conferma")
    sistema.importa(p, [("nuovo.csv", laboratorio("Sodio;140;mmol/L;136 - 145;", data="20/11/2026"))])
    elementi = sistema.apri_coda(p)["elementi"]
    assert elementi and all(e["decisione"] is None for e in elementi)
    assert all(e["precedente"]["decisione"] == "CONFERMO" for e in elementi)
    assert elementi[0]["precedente"]["deciso_da"] == "medico.reparto"


@pytest.mark.requisito("RF-REV-06", "RF-REV-07")
def test_una_correzione_impossibile_e_rifiutata(sistema):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [("a.csv", laboratorio(POTASSIO, "Sodio;illeggibile;mmol/L;136 - 145;"))])
    critico, riga = sistema.apri_coda(p)["elementi"]
    giusto = {
        "parametro": "Potassio",
        "operatore": None,
        "valore": "5.9",
        "unita": "mmol/L",
        "range_min": "3.5",
        "range_max": "5",
    }
    for sbagliato, motivo in (
        ({"valore": "590"}, "controllare la virgola"),
        ({"unita": "kg"}, "non prevista"),
        ({"range_min": "5", "range_max": "3.5"}, "minimo"),
    ):
        r = sistema.c.patch(
            f"/elementi/{critico['id']}",
            headers=sistema.medico,
            json={"decisione": "CORREGGO", "fonte_aperta": True, "durata_sec": 1, "valore": giusto | sbagliato},
        )
        assert r.status_code == 422 and motivo in r.json()["detail"]
    sodio = {
        "parametro": "Sodio",
        "operatore": None,
        "valore": "150",
        "unita": "mmol/L",
        "range_min": "136",
        "range_max": "145",
    }
    sistema.decidi(riga, "CORREGGO", 422, valore=sodio | {"riga": 99})
    sistema.decidi(riga, "CORREGGO", 422, valore=sodio | {"riga": 1})
    sistema.decidi(riga, "CORREGGO", valore=sodio | {"riga": 2})


# ------------------------------------------------------------------ regole
@pytest.mark.requisito("RF-GRA-06")
def test_una_soglia_senza_virgola_non_spegne_l_allarme(sistema):
    regola = {"codice": "LAB-K-02", "loinc": "2823-3", "unita": "mmol/L", "livello": "CRITICO", "fonte": "prova"}
    errore = sistema.post("/regole", regola | {"sotto": "2.8", "sopra": "62"}, sistema.responsabile, 422)
    assert "62" in errore["detail"] and "virgola" in errore["detail"]
    uguale = sistema.post("/regole", regola | {"sotto": "2.8", "sopra": "6.2"}, sistema.responsabile, 409)
    assert "già in vigore" in uguale["detail"]


@pytest.mark.requisito("RF-GRA-09")
def test_anteprima_di_una_regola(sistema):
    p = sistema.paziente("Rossi")
    for giorno, valore in ((1, "6,9"), (2, "6,1"), (3, "4,2"), (4, "2,7")):
        flag = "H" if valore > "5" else "L" if valore < "3,5" else ""
        riga = f"Potassio;{valore};mmol/L;3,5 - 5,0;{flag}"
        sistema.importa(p, [(f"{giorno}.csv", laboratorio(riga, data=f"0{giorno}/11/2026"))])
    regola = {"codice": "LAB-K-02", "loinc": "2823-3", "unita": "mmol/L", "livello": "CRITICO", "fonte": "prova"}
    proposta = sistema.post("/regole", regola | {"sopra": "6.0"}, sistema.responsabile, 201)
    righe = sistema.righe(p)
    impatto = sistema.get(f"/regole/{proposta['id']}/impatto", sistema.responsabile)
    assert impatto == {"valori": 4, "oggi": 2, "con_la_proposta": 2, "in_piu": 1, "in_meno": 1}
    assert sistema.righe(p) == righe  # l'anteprima non cambia nulla
    sistema.post(f"/regole/{proposta['id']}/approva", ruolo=sistema.responsabile)
    sistema.get(f"/regole/{proposta['id']}/impatto", sistema.responsabile, stato=409)


# ------------------------------------------------------------------ consultazione e versione discorsiva
@pytest.mark.requisito("RF-CON-01")
def test_l_elenco_dice_che_cosa_resta_da_fare(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    voce = next(x for x in sistema.get("/pazienti") if x["id"] == p)
    assert (voce["referti"], voce["critici"], voce["stato_sintesi"]) == (8, 1, "DA_VERIFICARE")
    assert voce["da_decidere"] == sistema.sintesi(p)["coda"]["totale"] > 0
    altri = [x for x in sistema.get("/pazienti") if x["id"] != p]
    assert all((x["referti"], x["critici"], x["da_decidere"]) == (0, 0, 0) for x in altri)


@pytest.mark.requisito("RF-CON-05")
def test_follow_up_con_scadenza_ed_esame_successivo(sistema):
    p = sistema.fascicolo("Rossi", "paziente-01")
    trovati = sistema.get(f"/pazienti/{p}/follow-up")
    vecchio = next(r for r in trovati if r["referto"]["data_esame"] == "2026-03-12")
    assert "6 mesi" in vecchio["follow_up"] and vecchio["scadenza"] == "2026-09-12"
    successivo = vecchio["esame_successivo"]
    assert (successivo["esame"], successivo["data_esame"]) == ("TC torace", "2026-11-15")  # non la TC addome
    assert next(r for r in trovati if "approfondimento" in r["follow_up"])["scadenza"] is None


@pytest.mark.requisito("RF-SIN-08")
def test_i_dati_importanti_dimenticati_dall_ia_vengono_aggiunti(sistema, monkeypatch):
    from app.servizi import discorsiva

    p = sistema.fascicolo("Rossi", "paziente-01")
    sintesi = sistema.sintesi(p)
    ia = discorsiva.servizio_ia()

    def scrive(frasi):
        def rispondi(_istruzioni, contenuto, _schema):
            codici = {r.split("] ", 1)[1]: r[1:].split("]")[0] for r in contenuto.splitlines()}
            dati = next(c for r, c in codici.items() if "sodio 134" in r)
            return json.dumps({"frasi": [{"testo": t, "dati": [dati]} for t in frasi]})

        monkeypatch.setattr(ia, "_chiedi", rispondi)

    scrive(["Il sodio è basso, 134 mmol/L."])
    frasi = sistema.post(f"/sintesi/{sintesi['id']}/discorsiva")
    omesse = [f["testo"] for f in frasi if f["controlli_falliti"] == "omesso"]
    assert frasi[0]["testo"] == "Il sodio è basso, 134 mmol/L." and frasi[0]["parole_nuove"] == []
    assert any(t.startswith("Critico: potassio 6,8") for t in omesse)
    controlli = [r["testo"] for r in sintesi["righe"] if r["sezione"] == "FOLLOW_UP"]
    assert controlli and set(controlli) <= set(omesse)
    scrive([])
    sistema.post(f"/sintesi/{sintesi['id']}/discorsiva", stato=503)
    assert sistema.sintesi(p)["discorsiva"]  # il testo precedente resta


@pytest.mark.requisito("RNF-AFF-03")
def test_la_sintesi_cambiata_mentre_l_ia_scrive(sistema, monkeypatch):
    from app.servizi import discorsiva

    p = sistema.fascicolo("Rossi", "paziente-01")
    coda = sistema.apri_coda(p)
    ia = discorsiva.servizio_ia()
    vera = ia._chiedi

    def lenta(*argomenti):
        # mentre l'IA scrive il medico può ancora decidere: la sintesi non resta bloccata
        sistema.decidi(coda["elementi"][0], "NON_PERTINENTE")
        return vera(*argomenti)

    monkeypatch.setattr(ia, "_chiedi", lenta)
    errore = sistema.post(f"/sintesi/{coda['id']}/discorsiva", stato=409)
    assert "è cambiata" in errore["detail"] and sistema.sintesi(p)["discorsiva"] == []


def test_i_referti_di_prova_non_hanno_avvisi(sistema):
    """I dati della demo devono restare puliti: nessun dubbio di identità né doppione inatteso."""
    p = sistema.fascicolo("Rossi", "paziente-01")
    assert all(r["dettaglio_stato"] is None for r in sistema.get(f"/pazienti/{p}")["referti"])
    assert referto("paziente-01", "01").exists()


# ------------------------------------------------------------------ dati mancanti nel referto


@pytest.mark.requisito("RF-IMP-08")
def test_senza_data_dell_esame_si_usa_quella_della_firma(sistema):
    p = sistema.paziente("Rossi")
    righe = laboratorio(POTASSIO).decode().replace("Data prelievo;10/11/2026", "Firmato il;11/11/2026 12:30")
    sistema.importa(p, [("firmato.csv", righe.encode())])
    (r,) = sistema.get(f"/pazienti/{p}")["referti"]
    assert (r["stato"], r["data_esame"], r["senza_data"]) == ("COMPLETATA", "2026-11-11", False)
    motivi = [e["motivo"] for e in sistema.apri_coda(p)["elementi"] if e["tipo"] == "REFERTO"]
    assert len(motivi) == 1 and "usata quella della firma, 11/11/2026" in motivi[0]


@pytest.mark.requisito("RF-IMP-08", "RF-AUD-01")
def test_la_data_che_manca_la_scrive_il_medico(sistema):
    p = sistema.paziente("Rossi")
    righe = laboratorio(POTASSIO).decode().replace("Data prelievo;10/11/2026\n", "")
    sistema.importa(p, [("senza.csv", righe.encode()), ("completo.csv", laboratorio(POTASSIO))])
    referti = {r["nome_file"]: r for r in sistema.get(f"/pazienti/{p}")["referti"]}
    assert referti["senza.csv"]["stato"] == "NON_INTERPRETATO" and referti["senza.csv"]["senza_data"]

    def scrivi(quale, giorno, chi=None):
        indirizzo = f"/pazienti/{p}/referti/{referti[quale]['id']}/data-esame"
        return sistema.c.post(indirizzo, headers=chi or sistema.medico, json={"data_esame": giorno}).status_code

    assert scrivi("senza.csv", "2099-01-01") == 422 and scrivi("senza.csv", "1950-01-01") == 422
    assert scrivi("completo.csv", "2026-11-12") == 409  # una data scritta nel file non si cambia
    assert scrivi("senza.csv", "2026-11-12", sistema.responsabile) == 403
    assert scrivi("senza.csv", "2026-11-12") == 202
    referti = {r["nome_file"]: r for r in sistema.get(f"/pazienti/{p}")["referti"]}
    assert (referti["senza.csv"]["stato"], referti["senza.csv"]["data_esame"]) == ("COMPLETATA", "2026-11-12")
    assert scrivi("senza.csv", "2026-11-13") == 409
    (voce,) = sistema.get("/audit", sistema.responsabile, azione="DATA_REFERTO")["voci"]
    assert "12/11/2026" in voce["dettagli"]


# ------------------------------------------------------------------ un referto vero nello stile, letto da gpt-oss-120b
# Frasi del referto n. 173 della raccolta PARROT v1.0 (inventato, licenza CC BY-NC-SA 4.0) e risposte date dal
# modello il 29/12/2026: servono a non ripetere le domande inutili e l'omissione trovate quel giorno.
STILE_REALE = """Codice fiscale: RSSMRA58E14X000T
Paziente: Mario Rossi
Data esame: 02/12/2026

REPERTI
In quadro di severa diverticolosi colon-sigmoidea si rileva diverticolo del sigma con lieve ispessimento parietale
come da flogosi acuta.
Reni (millimetrica formazione litiasica al gruppo caliceale medio di destra, in atto non ostruente).
Vie biliari non dilatate.
Non distensione delle anse intestinali né livelli idroaerei.
"""


@pytest.fixture
def ia_vera(monkeypatch):
    from app.adattatori.servizio_ia import Chiamata, Estrazione, RepertoIA, ServizioIA
    from app.servizi import elaborazione

    def reperto(frase, citazione, polarita="PRESENTE", sede=None):
        return RepertoIA(
            frase=frase, citazione=citazione, entita=citazione, sede=sede, polarita=polarita, certezza="CERTO",
            confronto=None, data_confronto=None, follow_up=None,
        )  # fmt: skip

    class Finta:
        prepara_testo = staticmethod(ServizioIA.prepara_testo)

        def estrai_reperti(self, testo):
            reperti = [
                reperto(1, "diverticolo del sigma"),
                reperto(1, "lieve ispessimento parietale", sede="colon-sigmoidea"),
                reperto(
                    2,
                    "millimetrica formazione litiasica al gruppo caliceale medio di destra, in atto non ostruente",
                    sede="rene destro, gruppo caliceale medio",
                ),
                reperto(3, "Vie biliari", "ASSENTE"),
                reperto(4, "distensione delle anse intestinali", "ASSENTE"),
                reperto(4, "livelli idroaerei", "ASSENTE", "intestino"),
            ]
            return Estrazione(reperti=reperti, frasi_non_cliniche=[]), Chiamata("finto", "1", "richiesta", "risposta")

    monkeypatch.setattr(elaborazione, "servizio_ia", Finta)


@pytest.mark.requisito("RF-COP-02", "RF-VER-02")
def test_il_quadro_generale_dimenticato_si_segnala(sistema, ia_vera):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [("stile-reale.txt", STILE_REALE.encode())])
    elementi = sistema.apri_coda(p)["elementi"]
    # «rene destro» per «reni ... di destra» e «intestino» per «intestinali» non sono dubbi
    assert [(e["tipo"], (e["dato"] or e["frase"]).get("entita")) for e in elementi] == [
        ("DATO", "Vie biliari"),
        ("FRASE", None),
        ("FRASE", None),
    ]
    dettagli = [e["frase"]["dettaglio_copertura"] for e in elementi if e["tipo"] == "FRASE"]
    assert sorted(dettagli) == ["non estratto: dilatazione", "non estratto: diverticolosi, flogosi"]


@pytest.mark.requisito("RF-REV-04", "RF-REV-06")
def test_corretto_un_dato_non_si_chiede_di_nuovo_della_stessa_frase(sistema, ia_vera):
    p = sistema.paziente("Rossi")
    sistema.importa(p, [("stile-reale.txt", STILE_REALE.encode())])
    coda = sistema.apri_coda(p)
    vie = next(e for e in coda["elementi"] if e["tipo"] == "DATO")
    giusto = {"entita": "dilatazione delle vie biliari", "polarita": "ASSENTE", "certezza": "CERTO"}

    def domande():
        elementi = sistema.get(f"/sintesi/{coda['id']}/coda")["elementi"]
        assert [e["ordine"] for e in elementi] == list(range(1, len(elementi) + 1))
        return [e["frase"]["dettaglio_copertura"] for e in elementi if e["tipo"] == "FRASE"]

    sistema.decidi(vie, "CORREGGO", reperto=giusto)
    assert domande() == ["non estratto: diverticolosi, flogosi"]
    assert any("Assente: dilatazione delle vie biliari" in r for r in sistema.righe(p))
    sistema.decidi(vie, "CONFERMO")  # ha cambiato idea: la domanda sulla frase torna
    assert sorted(domande()) == ["non estratto: dilatazione", "non estratto: diverticolosi, flogosi"]

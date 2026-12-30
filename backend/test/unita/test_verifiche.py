"""Analizzatore a regole, verifiche V1-V3, copertura delle frasi e pseudonimizzazione."""

from datetime import date
from types import SimpleNamespace as N

import pytest

from app.dominio import verifiche
from app.dominio.pseudonimi import pseudonimizza
from app.dominio.tipi import (
    Certezza,
    EsitoConfronto,
    EsitoVerifica,
    FraseReferto,
    MotivoNonClinica,
    Polarita,
    Sezione,
    StatoCopertura,
)
from test.conftest import RADICE, annotazione

FRASI = [
    (f"{a.parent.name}/{a.name}", f)
    for a in sorted((RADICE / "dati-test/annotazioni").glob("*/*.json"))
    if (x := annotazione(RADICE / "dati-test/referti" / a.parent.name / a.name.removesuffix(".json")))["tipo"]
    == "IMAGING"
    for f in x["frasi"]
]


def reperto(
    entita,
    citazione="",
    inizio=0,
    sede=None,
    polarita="PRESENTE",
    certezza="CERTO",
    confronto=None,
    data_confronto=None,
    follow_up=None,
):
    return N(
        entita=entita,
        citazione=citazione,
        inizio=inizio,
        fine=inizio + len(citazione),
        sede=sede,
        polarita=Polarita(polarita),
        certezza=Certezza(certezza),
        confronto=confronto and EsitoConfronto(confronto),
        data_confronto=data_confronto,
        follow_up=follow_up,
    )


def frase(testo, inizio=0, sezione=Sezione.REPERTI):
    return FraseReferto(1, inizio, inizio + len(testo), sezione, testo)


@pytest.mark.requisito("RF-VER-04", "RNF-MAN-03")
def test_analizzatore_concorda_con_le_annotazioni(conf):
    diversi = []
    for nome, f in FRASI:
        for r in f["reperti"]:
            letto = conf.analizzatore.analizza(f["testo"], r["entita"])
            if (letto.polarita, letto.certezza, letto.confronto) != (r["polarita"], r["certezza"], r["confronto"]):
                diversi.append((nome, f["testo"], r["entita"], letto))
    assert not diversi


@pytest.mark.requisito("RF-VER-04", "RF-VER-05")
@pytest.mark.parametrize(
    "testo, entita, polarita, certezza, espressione",
    [
        (
            "Non si apprezzano lesioni focali epatiche.",
            "lesioni focali epatiche",
            "ASSENTE",
            "CERTO",
            "non si apprezzano",
        ),
        ("Non si può escludere una frattura.", "frattura", "PRESENTE", "POSSIBILE", "non si può escludere"),
        ("Non versamento, ma si osserva un nodulo.", "nodulo", "PRESENTE", "CERTO", "nessuna espressione"),
        ("Opacità compatibile con polmonite.", "polmonite", "PRESENTE", "PROBABILE", "compatibile con"),
        ("Versamento pleurico assente.", "Versamento pleurico", "ASSENTE", "CERTO", "assente"),
        ("Nodulo di 5 mm; non linfonodi.", "Nodulo di 5 mm", "PRESENTE", "CERTO", "nessuna espressione"),
        ("Esame negativo per versamento.", "versamento", "ASSENTE", "CERTO", "negativo per"),
        ("Non è esclusa una frattura.", "frattura", "PRESENTE", "POSSIBILE", "non è esclusa"),
    ],
)
def test_analizzatore_casi_singoli(conf, testo, entita, polarita, certezza, espressione):
    letto = conf.analizzatore.analizza(testo, entita)
    assert (letto.polarita, letto.certezza, letto.espressione) == (polarita, certezza, espressione)


@pytest.mark.requisito("RNF-MAN-02")
def test_una_nuova_espressione_nel_file_viene_applicata(tmp_path):
    import shutil

    from app.configurazione import carica

    shutil.copytree(RADICE / "config", tmp_path / "config")
    testo = "Esclusi noduli."
    assert carica(tmp_path / "config").analizzatore.analizza(testo, "noduli").polarita == Polarita.PRESENTE
    lista = tmp_path / "config/contesto/it.yaml"
    lista.write_text(
        lista.read_text("utf-8").replace(
            "\nnegazione:\n", '\nnegazione:\n  - { espressione: "esclusi", direzione: avanti, finestra: 5 }\n'
        ),
        "utf-8",
    )
    assert carica(tmp_path / "config").analizzatore.analizza(testo, "noduli").polarita == Polarita.ASSENTE


@pytest.mark.requisito("RF-VER-01")
def test_v1_citazione_assente_o_in_un_altra_frase():
    testo = "Fegato nella norma. Milza nella norma."
    prima = frase("Fegato nella norma.")
    assert (
        verifiche.verifica_esistenza(reperto("Fegato", "Fegato nella norma"), testo, prima).esito
        == EsitoVerifica.SUPERATA
    )
    assert (
        verifiche.verifica_esistenza(reperto("Fegato", "Fegato ingrandito"), testo, prima).esito
        == EsitoVerifica.FALLITA
    )
    assert (
        verifiche.verifica_esistenza(reperto("Milza", "Milza nella norma", 20), testo, prima).esito
        == EsitoVerifica.FALLITA
    )


@pytest.mark.requisito("RF-VER-02")
def test_v2_entita_nella_frase(conf):
    polmone = frase("Addensamento al lobo inferiore del polmone destro.")

    def esito(r, f=polmone):
        return verifiche.verifica_attribuzione(r, f, conf.lessico).esito

    assert esito(reperto("lesioni focali epatiche")) == EsitoVerifica.FALLITA
    assert esito(reperto("Addensamento")) == EsitoVerifica.SUPERATA
    assert esito(reperto("consolidazioni")) == EsitoVerifica.SUPERATA  # sinonimo del lessico
    assert esito(reperto("Addensamento", sede="polmone sinistro")) == EsitoVerifica.FALLITA


@pytest.mark.requisito("RF-VER-02")
@pytest.mark.parametrize(
    "testo, entita, altro, motivo",
    [
        ("Nodulo di 6 mm al polmone.", "Nodulo di 6 mm", {}, None),
        ("Nodulo di 6 mm al polmone.", "Nodulo di 16 mm", {}, "misura 16"),
        ("Nodulo di 6 mm al polmone.", "Nodulo maligno", {}, "maligno"),
        ("Nodulo al polmone destro, cisti al rene sinistro.", "Nodulo", {"sede": "polmone destro"}, None),
        ("Nodulo al polmone destro, cisti al rene sinistro.", "Nodulo", {"sede": "polmone sinistro"}, "lato"),
        ("Nodulo al polmone destro, cisti al rene sinistro.", "Nodulo", {"sede": "rene sinistro"}, "lato"),
        ("A sinistra nodulo di 5 mm, a destra cisti.", "nodulo di 5 mm", {"sede": "sinistra"}, None),
        ("Reni destro e sinistro in sede.", "Reni in sede", {"sede": "destro e sinistro"}, None),
        ("Nodulo; si consiglia controllo TC a 6 mesi.", "Nodulo", {"follow_up": "controllo TC a 6 mesi"}, None),
        ("Nodulo; si consiglia controllo TC a 6 mesi.", "Nodulo", {"follow_up": "controllo TC a 60 mesi"}, "controllo"),
        ("Nodulo; si consiglia controllo TC a 6 mesi.", "Nodulo", {"follow_up": "biopsia"}, "controllo"),
    ],
)
def test_v2_misure_lato_e_controllo_consigliato(conf, testo, entita, altro, motivo):
    esito = verifiche.verifica_attribuzione(reperto(entita, **altro), frase(testo), conf.lessico)
    assert (motivo is None) == (esito.esito == EsitoVerifica.SUPERATA), esito
    assert motivo is None or motivo in esito.dettaglio


@pytest.mark.requisito("RF-VER-03")
def test_v2_data_ed_esame_di_confronto(conf):
    f = frase("Nodulo di 6 mm, invariato rispetto alla TC del 12/03/2026.")
    giusto, sbagliato = (
        verifiche.verifica_attribuzione(reperto("Nodulo di 6 mm", data_confronto=d), f, conf.lessico)
        for d in (date(2026, 3, 12), date(2026, 3, 13))
    )
    assert giusto.esito == EsitoVerifica.SUPERATA
    assert sbagliato.esito == EsitoVerifica.FALLITA and "data" in sbagliato.dettaglio

    giorno = date(2026, 3, 12)
    rx, tc = N(esame="RX torace", data_esame=giorno), N(esame="TC torace", data_esame=giorno)
    trova = conf.confronti.trova
    assert trova(giorno, f.testo, [rx, tc]) is tc  # stessa data, tipo di esame giusto
    assert trova(giorno, f.testo, [rx]) is None
    assert trova(giorno, "Stabile rispetto all'esame del 12 marzo 2026.", [rx]) is rx  # tipo non nominato
    assert trova(giorno, "Alla TC odierna, invariato rispetto alla radiografia del 12.3.26.", [tc, rx]) is rx


@pytest.mark.requisito("RF-VER-04")
def test_v3_segnala_la_discordanza(conf):
    f = frase("Non si apprezzano lesioni focali epatiche.")
    controllo, atteso = verifiche.verifica_interpretazione(reperto("lesioni focali epatiche"), f, conf.analizzatore)
    assert controllo.esito == EsitoVerifica.DISCORDANZA and "polarità" in controllo.dettaglio
    assert atteso.polarita == Polarita.ASSENTE


@pytest.mark.requisito("RF-COP-01")
def test_copertura_concorda_con_le_annotazioni(conf):
    diverse = []
    for nome, f in FRASI:
        reperti = [N(entita=r["entita"], sede=r["sede"], follow_up=r["follow_up"]) for r in f["reperti"]]
        stato, _ = conf.copertura.stato(f["testo"], Sezione(f["sezione"]), reperti, f["motivo"])
        if stato != f["copertura"]:
            diverse.append((nome, f["testo"], stato))
    assert not diverse


@pytest.mark.requisito("RF-COP-01")
@pytest.mark.parametrize(
    "testo, reperti, atteso, manca",
    [
        ("Colecisti distesa, con calcoli.", [reperto("Colecisti distesa")], "PARZIALE", "calcolo"),
        ("Nodulo di 6 mm.", [reperto("Nodulo")], "PARZIALE", "6 mm"),
        ("Si consiglia controllo del nodulo.", [reperto("nodulo")], "PARZIALE", "follow-up"),
        ("Nodulo di 6 mm.", [], "NON_COPERTA", None),
        ("Nodulo a destra e nodulo a sinistra.", [reperto("Nodulo", sede="destra")], "PARZIALE", "lato sinistro"),
        ("Noduli con emorragia.", [reperto("Noduli")], "PARZIALE", "emorragia"),
    ],
)
def test_copertura_parziale_dice_che_cosa_manca(conf, testo, reperti, atteso, manca):
    stato, dettaglio = conf.copertura.stato(testo, Sezione.REPERTI, reperti, None)
    assert stato == atteso and (manca is None or manca in dettaglio)


@pytest.mark.requisito("RF-COP-02", "RF-EST-04")
@pytest.mark.parametrize(
    "testo, sezione, atteso",
    [
        ("Esame eseguito in urgenza.", Sezione.TECNICA, StatoCopertura.NON_CLINICA),
        ("Quadro stazionario.", Sezione.CONCLUSIONI, StatoCopertura.NON_COPERTA),
        ("Esame mirato al fegato.", Sezione.TECNICA, StatoCopertura.NON_COPERTA),
        ("Strati di 3 mm.", Sezione.TECNICA, StatoCopertura.NON_COPERTA),
        ("Quadro stazionario rispetto a prima.", Sezione.REPERTI, StatoCopertura.NON_COPERTA),
        ("Esame limitato dalla scarsa collaborazione.", Sezione.REPERTI, StatoCopertura.NON_CLINICA),
    ],
)
def test_limiti_alla_classificazione_non_clinica(conf, testo, sezione, atteso):
    assert conf.copertura.stato(testo, sezione, [], MotivoNonClinica.TECNICA_ESAME)[0] == atteso


@pytest.mark.requisito("RNF-PRI-02")
def test_segnaposto_della_stessa_lunghezza():
    testo = (
        "Il sig. ROSSI Mario, nato il 14/05/1958 (14 maggio 1958), CF RSSMRA58E14X000T. Mucosa di colore rossiccio; "
        "TC del 12/03/2026."
    )
    nuovo = pseudonimizza(testo, "Mario", "Rossi", "RSSMRA58E14X000T", date(1958, 5, 14))
    assert len(nuovo) == len(testo)
    assert not any(x in nuovo for x in ("ROSSI", "Mario", "1958", "RSSMRA"))
    assert "rossiccio" in nuovo and "TC del 12/03/2026" in nuovo


@pytest.mark.requisito("RF-VER-02")
@pytest.mark.parametrize(
    "frase, sede, estranea",
    [
        ("Calcolo ai reni, a destra.", "rene destro", []),
        ("Calcolo al rene dx.", "rene destro", []),
        ("Non distensione delle anse intestinali.", "intestino", []),
        ("Calcolo ai reni, a destra.", "rene sinistro", ["sinistro"]),
        ("Cisti nel segmento S3.", "segmento S6", ["s6"]),
        ("Nodulo superficiale.", "lobo superiore", ["lobo", "superiore"]),
        ("Segni di colecistite acuta.", "colecisti", ["colecisti"]),
        ("Linfonodi mediastinici.", "lobo medio", ["lobo", "medio"]),
    ],
)
def test_sede_declinata_o_diversa(conf, frase, sede, estranea):
    from app.dominio.verifiche import _sede_estranea

    assert _sede_estranea(sede, frase, conf.lessico) == estranea

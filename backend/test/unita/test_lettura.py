"""Lettura dei referti: parser di laboratorio e divisione in frasi, confrontati con le annotazioni."""

import re
from datetime import timedelta
from decimal import Decimal

import pdfplumber
import pytest

from app.dominio.laboratorio import FormatoNonRiconosciuto
from app.dominio.tipi import Sezione
from test.conftest import RADICE, annotazione, referto

ANNOTATI = [
    RADICE / "dati-test/referti" / f.parent.name / f.name.removesuffix(".json")
    for f in sorted((RADICE / "dati-test/annotazioni").glob("*/*.json"))
]
LABORATORIO = [
    p for p in ANNOTATI if annotazione(p)["tipo"] == "LABORATORIO" and annotazione(p)["stato_atteso"] == "COMPLETATA"
]
IMAGING = [p for p in ANNOTATI if annotazione(p)["tipo"] == "IMAGING"]


def leggi(conf, percorso):
    lettori = {".csv": conf.parser.leggi_csv, ".json": conf.parser.leggi_fhir, ".pdf": conf.parser.leggi_pdf}
    return lettori[percorso.suffix](percorso.read_bytes())


@pytest.mark.requisito("RF-LAB-01", "RNF-MAN-03")
@pytest.mark.parametrize("percorso", LABORATORIO, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_ogni_campo_di_ogni_riga_coincide_con_l_annotazione(conf, percorso):
    def d(x):
        return None if x is None else Decimal(str(x))

    attese = [
        (
            r["riga"],
            r["parametro"],
            r["loinc"],
            r["operatore"],
            d(r["valore"]),
            r["unita"],
            d(r["range_min"]),
            d(r["range_max"]),
            r["indicatore"],
        )
        for r in annotazione(percorso)["righe"]
        if r["leggibile"]
    ]
    lette = [
        (v.riga, v.parametro, v.loinc, v.operatore, v.valore, v.unita, v.range_min, v.range_max, v.flag_lab)
        for v in leggi(conf, percorso).valori
    ]
    assert lette == attese


@pytest.mark.requisito("RF-LAB-01")
def test_il_pdf_riporta_anche_la_pagina(conf):
    assert {v.pagina for v in leggi(conf, referto("paziente-01", "05")).valori} == {1}


@pytest.mark.requisito("RNF-COM-01")
def test_fhir_valore_unita_e_loinc(conf):
    potassio = leggi(conf, referto("paziente-01", "04")).valori[0]
    assert (potassio.loinc, str(potassio.valore), potassio.unita) == ("2823-3", "5.4", "mmol/L")


@pytest.mark.requisito("RNF-COM-01")
def test_fhir_singola_observation_con_comparatore(conf):
    testo = """{"resourceType": "Observation", "status": "final", "effectiveDateTime": "2026-11-13",
      "code": {"coding": [{"system": "http://loinc.org", "code": "1988-5"}], "text": "PCR"},
      "valueQuantity": {"value": 0.5, "comparator": "<", "unit": "mg/L"},
      "referenceRange": [{"high": {"value": 5.0}}]}"""
    v = conf.parser.leggi_fhir(testo.encode()).valori[0]
    assert (v.operatore, v.valore, v.unita, v.range_min) == ("<", Decimal("0.5"), "mg/L", None)


@pytest.mark.requisito("RF-LAB-02")
def test_riga_illeggibile_non_viene_indovinata(conf):
    t = leggi(conf, referto("paziente-04", "02"))
    assert t.righe_non_lette == [2] and len(t.valori) == 2


@pytest.mark.requisito("RF-LAB-03")
def test_colonne_in_ordine_non_previsto(conf):
    with pytest.raises(FormatoNonRiconosciuto):
        leggi(conf, referto("paziente-04", "04"))


@pytest.mark.requisito("RF-LAB-02")
@pytest.mark.parametrize("scritto", ["1.234,5", "4.6", "n.d.", "4,6*", "-3,2", ""])
def test_un_numero_dubbio_rende_la_riga_non_letta(conf, scritto):
    originale = referto("paziente-01", "03").read_text("utf-8")
    t = conf.parser.leggi_csv(originale.replace("Potassio;4,6;", f"Potassio;{scritto};").encode())
    assert t.righe_non_lette == [1]


@pytest.mark.requisito("RF-EST-01", "RNF-MAN-03")
@pytest.mark.parametrize("percorso", IMAGING, ids=lambda p: f"{p.parent.name}/{p.name}")
def test_frasi_e_sezioni_coincidono_con_l_annotazione(conf, percorso):
    if percorso.suffix == ".pdf":
        with pdfplumber.open(percorso) as pdf:
            grezzo = "\n".join(p.extract_text() for p in pdf.pages)
    else:
        grezzo = percorso.read_text("utf-8")
    metadati, testo, frasi = conf.lettore.leggi(grezzo)
    attese = [(f["numero"], f["sezione"], f["testo"]) for f in annotazione(percorso)["frasi"]]
    assert [(f.numero, f.sezione, f.testo) for f in frasi] == attese
    assert all(testo[f.inizio : f.fine] == f.testo for f in frasi)
    assert metadati.data_esame.isoformat() == annotazione(percorso)["data_esame"]


@pytest.mark.requisito("RF-EST-01")
def test_abbreviazioni_decimali_e_titoli_sulla_stessa_riga(conf):
    _, _, frasi = conf.lettore.leggi(
        "Reperti: Coledoco di 1.5 cm (v.n. 0,7). Nodulo al lobo dx. di 6 mm.\nConclusioni: Nodulo dx."
    )
    assert [(f.sezione, f.testo) for f in frasi] == [
        (Sezione.REPERTI, "Coledoco di 1.5 cm (v.n. 0,7)."),
        (Sezione.REPERTI, "Nodulo al lobo dx. di 6 mm."),
        (Sezione.CONCLUSIONI, "Nodulo dx."),
    ]


def test_una_riga_ignota_nell_intestazione_diventa_una_frase(conf):
    """Niente si perde in silenzio: solo le etichette conosciute sono metadati."""
    _, _, frasi = conf.lettore.leggi("Paziente: Mario Rossi\nOsservazioni: sospetta frattura\nREPERTI\nNon fratture.")
    assert [f.testo for f in frasi] == ["Osservazioni: sospetta frattura", "Non fratture."]


@pytest.mark.requisito("RF-EST-01")
@pytest.mark.parametrize(
    "testo, attese",
    [
        ("Cfr. esame prec. del 12/03. Nodulo.", ["Cfr. esame prec. del 12/03.", "Nodulo."]),
        ("N.B. controllo utile. Fegato regolare.", ["N.B. controllo utile.", "Fegato regolare."]),
        ("Non versa-\nmento pleurico.\nNodulo medio-\nbasale.", ["Non versamento pleurico.", "Nodulo medio-basale."]),
    ],
)
def test_frasi_spezzate_dai_punti_o_dall_impaginazione(conf, testo, attese):
    assert [f.testo for f in conf.lettore.leggi(f"REPERTI\n{testo}")[2]] == attese


@pytest.mark.requisito("RNF-PRI-03")
def test_i_dati_personali_in_testa_non_diventano_frasi(conf):
    testa = "Nome e cognome: Mario Rossi\nC.F.: RSSMRA58E14X000T\nTelefono: 333 1234567\nIndirizzo: via Roma 3\n"
    metadati, _, frasi = conf.lettore.leggi(testa + "Data esame: 12/03/2026\n\nREPERTI\nNodulo.")
    assert (metadati.paziente, metadati.codice_fiscale) == ("Mario Rossi", "RSSMRA58E14X000T")
    assert [f.testo for f in frasi] == ["Nodulo."]


@pytest.mark.requisito("RNF-COM-01", "RF-LAB-03")
@pytest.mark.parametrize(
    "contenuto",
    [
        b'{"resourceType": "Bundle", "entry": [null]}',
        b'{"resourceType": "Observation", "code": "Potassio"}',
        b'{"resourceType": "Observation", "referenceRange": [{"low": {"value": "tre"}}]}',
        b'{"resourceType": "Bundle", "entry": ' + b"[" * 100_000 + b"]" * 100_000 + b"}",
    ],
)
def test_fhir_malformato(conf, contenuto):
    with pytest.raises(FormatoNonRiconosciuto):
        conf.parser.leggi_fhir(contenuto)


@pytest.mark.requisito("RNF-COM-01")
def test_fhir_l_orario_e_quello_italiano(conf):
    testo = referto("paziente-01", "04").read_text("utf-8")
    originale = conf.parser.leggi_fhir(testo.encode()).metadati.data_esame
    spostato = re.sub(r'"effectiveDateTime": "[^"]+"', f'"effectiveDateTime": "{originale}T23:30:00Z"', testo)
    assert conf.parser.leggi_fhir(spostato.encode()).metadati.data_esame == originale + timedelta(days=1)


@pytest.mark.requisito("RF-LAB-03")
@pytest.mark.parametrize("contenuto, motivo", [(b"%PDF-1.4 ciao", "danneggiato"), ("password", "password")])
def test_pdf_che_non_si_apre(conf, contenuto, motivo):
    if contenuto == "password":
        contenuto = (RADICE / "backend/test/file/protetto.pdf").read_bytes()
    with pytest.raises(FormatoNonRiconosciuto, match=motivo):
        conf.parser.leggi_pdf(contenuto)


@pytest.mark.requisito("RF-LAB-01")
def test_csv_in_utf16_e_segni_di_confronto(conf):
    testo = referto("paziente-01", "03").read_text("utf-8").replace("Potassio;4,6;", "Potassio;≥7,0;")
    potassio = conf.parser.leggi_csv(testo.encode("utf-16")).valori[0]
    assert (potassio.operatore, potassio.valore) == (">=", Decimal("7.0"))

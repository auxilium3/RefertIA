"""Ricerca di data, medico e paziente in tutto il referto (RF-IMP-08)."""

from datetime import date, datetime

import pytest

from app.dominio.etichette import leggi_data
from app.dominio.identita import data_dell_esame

REPERTI = "REPERTI\nNodulo di 6 mm al lobo superiore destro.\nNon versamento pleurico.\n"


@pytest.mark.requisito("RF-IMP-08")
@pytest.mark.parametrize(
    "scritta, attesa",
    [
        ("02/12/2026", datetime(2026, 12, 2)),
        ("2-12-2026 ore 16.30", datetime(2026, 12, 2, 16, 30)),
        ("02.12.2026, 16:30", datetime(2026, 12, 2, 16, 30)),
        ("2026-12-02T16:30", datetime(2026, 12, 2, 16, 30)),
        ("2 Dicembre 2026 alle ore 16:30", datetime(2026, 12, 2, 16, 30)),
        ("1° marzo 2026", datetime(2026, 3, 1)),
        ("31/02/2026", None),
        ("02/12/26", None),
        ("dicembre 2026", None),
        ("", None),
        (None, None),
    ],
)
def test_date_scritte_in_modi_diversi(scritta, attesa):
    assert leggi_data(scritta) == attesa


@pytest.mark.requisito("RF-IMP-08")
def test_piu_dati_sulla_stessa_riga(conf):
    m, _, frasi = conf.lettore.leggi(
        "Paziente: Mario Rossi Nato il 14/05/1958 C.F.: RSSMRA58E14X000T\nTC TORACE SENZA MDC\n"
        "Data dell’esame: 2 dicembre 2026 Medico radiologo: Dott. Piero Esempio\n\n" + REPERTI
    )
    assert (m.paziente, m.data_nascita, m.codice_fiscale) == ("Mario Rossi", date(1958, 5, 14), "RSSMRA58E14X000T")
    assert (m.esame, m.data_esame, m.autore) == ("TC TORACE SENZA MDC", date(2026, 12, 2), "Dott. Piero Esempio")
    assert len(frasi) == 2


@pytest.mark.requisito("RF-IMP-08")
def test_firma_e_data_in_fondo(conf):
    m, testo, frasi = conf.lettore.leggi(
        REPERTI + "\nIl Medico Radiologo\nDott.ssa Laura Esempio\nFirmato il: 02/12/2026 16:30\n"
    )
    assert (m.autore, m.data_firma) == ("Dott.ssa Laura Esempio", datetime(2026, 12, 2, 16, 30))
    assert [f.testo for f in frasi] == ["Nodulo di 6 mm al lobo superiore destro.", "Non versamento pleurico."]
    assert "Firmato il: 02/12/2026 16:30" in testo and all(testo[f.inizio : f.fine] == f.testo for f in frasi)
    giorno, avviso = data_dell_esame(m)
    assert giorno == date(2026, 12, 2) and "quella della firma, 02/12/2026" in avviso


@pytest.mark.requisito("RF-IMP-08", "RF-COP-01")
@pytest.mark.parametrize(
    "riga",
    [
        "Esame: eseguito a letto del paziente.",
        "Paziente: scarsamente collaborante.",
        "Radiologo: segnala nodulo di 8 mm.",
        "Data esame: non riportata",
        "Dott. Rossi informato del nodulo di 8 mm.",
        "Il medico curante valuti il nodulo.",
        "TC del 12/03/2026: nodulo invariato.",
    ],
)
def test_una_frase_non_viene_scambiata_per_un_dato(conf, riga):
    _, _, frasi = conf.lettore.leggi(REPERTI + "\n" + riga + "\n")
    assert riga in [f.testo for f in frasi]


@pytest.mark.requisito("RF-IMP-08", "RF-COP-01")
def test_un_nome_a_capo_resta_nella_frase(conf):
    _, _, frasi = conf.lettore.leggi(
        "REPERTI\nNodulo di 8 mm, caso discusso con il\nDott. Mario Rossi\nper il seguito.\n"
    )
    assert [f.testo for f in frasi] == ["Nodulo di 8 mm, caso discusso con il Dott. Mario Rossi per il seguito."]


@pytest.mark.requisito("RF-IMP-08")
@pytest.mark.parametrize(
    "titolo, riconosciuto",
    [("ECOGRAFIA ADDOME COMPLETO", True), ("RX torace", True), ("TC negativa", False), ("RX torace invariata", False)],
)
def test_titolo_dell_esame_senza_etichetta(conf, titolo, riconosciuto):
    m, _, frasi = conf.lettore.leggi(titolo + "\nData esame: 02/12/2026\n\n" + REPERTI)
    assert (m.esame == titolo) is riconosciuto and len(frasi) == (2 if riconosciuto else 3)


@pytest.mark.requisito("RF-IMP-08", "RF-COP-01")
def test_righe_ripetute_su_ogni_pagina(conf):
    prima = "Ospedale di prova\nPaziente: Mario Rossi\nREPERTI\nNodulo di 6 mm al lobo\nDocumento di prova\nPag. 1 di 2"
    seconda = (
        "Ospedale di prova\nPaziente: Mario Rossi\nsuperiore destro.\nNon versamento.\nDocumento di prova\nPag. 2 di 2"
    )
    m, testo, frasi = conf.lettore.leggi(prima + "\f" + seconda)
    assert m.paziente == "Mario Rossi"
    assert [f.testo for f in frasi] == ["Nodulo di 6 mm al lobo superiore destro.", "Non versamento."]
    assert testo.count("Documento di prova") == 1
    # una frase clinica uguale in fondo a due pagine non si perde
    _, _, frasi = conf.lettore.leggi("REPERTI\nNon versamento.\fNon versamento.")
    assert len(frasi) == 2


@pytest.mark.requisito("RF-IMP-08", "RF-COP-01")
@pytest.mark.parametrize(
    "quesito",
    [
        "Quesito diagnostico: “sospetto nodulo polmonare in paziente con tosse e dolore al\nfianco sinistro”",
        "Quesito clinico: controllo di nodulo di 8 mm\n",
        "Indicazione clinica: sospetta polmonite.",
    ],
)
@pytest.mark.parametrize("titolo", ["", "TECNICA\n"])
def test_il_quesito_non_e_un_risultato(conf, quesito, titolo):
    _, testo, frasi = conf.lettore.leggi(titolo + quesito + "\n" + REPERTI)
    assert [f.testo for f in frasi] == ["Nodulo di 6 mm al lobo superiore destro.", "Non versamento pleurico."]
    assert quesito.split("\n")[0] in testo


@pytest.mark.requisito("RF-IMP-08", "RF-COP-01")
def test_quello_che_segue_il_quesito_resta(conf):
    _, _, frasi = conf.lettore.leggi("Quesito: tosse. Nodulo di 8 mm.\nQuesito: dolore\nVersamento a sinistra.\n")
    assert [f.testo for f in frasi] == ["Nodulo di 8 mm.", "Versamento a sinistra."]


@pytest.mark.requisito("RF-IMP-08")
def test_la_nota_in_testa_puo_andare_a_capo(conf):
    _, _, frasi = conf.lettore.leggi("Nota: referto inventato,\nintestazione aggiunta\nEsame: TC torace\n\n" + REPERTI)
    assert len(frasi) == 2
    _, _, frasi = conf.lettore.leggi("Esame: TC torace\ncon nodulo di 8 mm\n\n" + REPERTI)  # qui invece può servire
    assert frasi[0].testo == "con nodulo di 8 mm"

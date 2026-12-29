"""Controlli L1-L5 e regole di gravità."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as N

import pytest

from app.dominio import gravita
from app.dominio.tipi import EsitoVerifica, LivelloGravita, StatoRegola
from test.conftest import annotazione, referto


def valore(v, unita="mmol/L", loinc="2823-3", operatore=None, minimo=D("3.5"), massimo=D("5.0")):
    return N(valore=D(v), unita=unita, loinc=loinc, operatore=operatore, range_min=minimo, range_max=massimo)


def regola(
    codice="LAB-K-02",
    versione="1.1",
    loinc="2823-3",
    unita="mmol/L",
    sotto=None,
    sopra=None,
    variazione=None,
    relativa=None,
    giorni=None,
    stato=StatoRegola.APPROVATA,
):
    livello = LivelloGravita.VARIAZIONE_RILEVANTE if variazione else LivelloGravita.CRITICO
    return N(
        codice=codice,
        versione=versione,
        loinc=loinc,
        unita=unita,
        sotto=sotto,
        sopra=sopra,
        variazione=variazione,
        variazione_relativa=relativa,
        entro_giorni=giorni,
        livello=livello,
        stato=stato,
    )


POTASSIO = regola(sotto=D("2.8"), sopra=D("6.2"))
CREATININA = regola("LAB-CREA-V01", "1.0", "2160-0", "mg/dL", variazione=D("0.5"), relativa=True, giorni=7)
OGGI = date(2026, 11, 14)


@pytest.mark.requisito("RF-LAB-04")
def test_ogni_valore_fallisce_il_solo_controllo_previsto(conf):
    percorso = referto("paziente-04", "01")
    t = conf.parser.leggi_csv(percorso.read_bytes())
    falliti = [
        [
            c.tipo
            for c in gravita.controlli_laboratorio(v, t.metadati.laboratorio, conf.dizionario, conf.intervalli)
            if c.esito == EsitoVerifica.FALLITA
        ]
        for v in t.valori
    ]
    assert falliti == [r["controlli_falliti"] for r in annotazione(percorso)["righe"]]


@pytest.mark.requisito("RF-GRA-01")
def test_fuori_intervallo():
    assert gravita.posizione_nell_intervallo(valore("5.4")) == "H"
    assert gravita.posizione_nell_intervallo(valore("4.2")) is None
    assert gravita.posizione_nell_intervallo(valore("5.0")) is None  # l'estremo è nella norma
    assert gravita.posizione_nell_intervallo(valore("3.4")) == "L"


@pytest.mark.requisito("RF-GRA-01")
@pytest.mark.parametrize(
    "operatore, v, minimo, massimo, atteso",
    [
        ("<", "0.5", None, "5", None),
        ("<", "3", "3.5", "5", "L"),
        ("<", "4", "3.5", "5", "?"),
        (">", "6", "3.5", "5", "H"),
        (">", "4", "3.5", "5", "?"),
        (">", "90", "60", None, None),
    ],
)
def test_risultati_con_operatore(operatore, v, minimo, massimo, atteso):
    x = valore(v, operatore=operatore, minimo=minimo and D(minimo), massimo=massimo and D(massimo))
    assert gravita.posizione_nell_intervallo(x) == atteso


@pytest.mark.requisito("RF-GRA-02")
@pytest.mark.parametrize("v, critico", [("6.8", True), ("6.1", False), ("6.2", False), ("2.8", False), ("2.7", True)])
def test_critico_solo_oltre_la_soglia_della_regola(v, critico):
    regole = gravita.classifica(valore(v), OGGI, [], [POTASSIO]).regole
    assert [r.codice for r in regole] == (["LAB-K-02"] if critico else [])


@pytest.mark.requisito("RF-GRA-02")
def test_senza_regola_nessun_livello():
    assert gravita.classifica(valore("9.9"), OGGI, [], []) == ([], False, None)


@pytest.mark.requisito("RF-GRA-04")
def test_unita_diversa_non_viene_convertita():
    assert gravita.classifica(valore("6.9", unita="mEq/L"), OGGI, [], [POTASSIO]) == ([], True, None)


@pytest.mark.requisito("RF-GRA-05")
@pytest.mark.parametrize(
    "prima, dopo, giorno_prima, attesa",
    [
        ("1.0", "1.6", date(2026, 11, 11), True),
        ("1.0", "1.5", date(2026, 11, 11), False),
        ("1.0", "1.6", date(2026, 11, 7), True),
        ("1.0", "1.6", date(2026, 11, 6), False),
        ("2.0", "0.9", date(2026, 11, 13), True),
    ],
)
def test_variazione_relativa(prima, dopo, giorno_prima, attesa):
    vecchio, nuovo = (valore(v, "mg/dL", "2160-0") for v in (prima, dopo))
    esito = gravita.classifica(nuovo, OGGI, [(vecchio, giorno_prima)], [CREATININA])
    assert bool(esito.regole) == attesa
    assert esito.riferimento == ((vecchio, giorno_prima) if attesa else None)


@pytest.mark.requisito("RF-GRA-05")
def test_un_calo_lento_si_misura_sui_giorni_della_regola():
    """14, 12,1, 10,2 e 8,3: nessun passo supera 2 g/dL, ma in tre giorni l'emoglobina ne perde 5,7."""
    regola = N(
        **vars(CREATININA) | {"loinc": "718-7", "unita": "g/dL", "variazione": D("2"), "variazione_relativa": False}
    )
    prima = [(valore(v, "g/dL", "718-7"), date(2026, 11, g)) for v, g in (("14.0", 11), ("12.1", 12), ("10.2", 13))]
    esito = gravita.classifica(valore("8.3", "g/dL", "718-7"), OGGI, prima, [regola])
    assert esito.regole == [regola] and esito.riferimento == prima[0]
    assert gravita.classifica(valore("12.1", "g/dL", "718-7"), date(2026, 11, 12), prima[:1], [regola]).regole == []


@pytest.mark.requisito("RF-GRA-06", "RF-GRA-08")
def test_vale_l_ultima_versione_approvata():
    regole = [
        regola(versione="1.9", sopra=D(6)),
        regola(versione="1.10", sopra=D(7)),
        regola(versione="1.11", sopra=D(5), stato=StatoRegola.PROPOSTA),
    ]
    assert [r.versione for r in gravita.regole_in_vigore(regole)] == ["1.10"]

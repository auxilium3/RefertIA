"""Identità del paziente, doppioni e scadenze dei controlli: logica senza database."""

from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace as N

import pytest

from app.dominio.doppioni import copie
from app.dominio.identita import controlla_identita, stesso_nome
from app.dominio.pseudonimi import pseudonimizza
from app.dominio.scadenze import scadenza
from app.dominio.tipi import Metadati
from app.servizi.pazienti import nascita_nel_codice

OGGI = date(2026, 12, 29)
ROSSI = ("Mario", "Rossi", "RSSMRA58E14X000T", date(1958, 5, 14), OGGI)
GIUSTO = {
    "paziente": "Mario Rossi",
    "codice_fiscale": "RSSMRA58E14X000T",
    "data_nascita": date(1958, 5, 14),
    "data_esame": date(2026, 11, 10),
}


@pytest.mark.requisito("RF-IMP-07")
@pytest.mark.parametrize(
    "diverso, motivo, avviso",
    [
        ({}, None, None),
        ({"codice_fiscale": "rssmra 58e14 x000t"}, None, None),
        ({"paziente": "ROSSI MARIO"}, None, None),
        ({"codice_fiscale": "BNCLCU65S03X000O"}, "codice fiscale", None),
        ({"data_esame": None}, "manca la data", None),
        ({"data_esame": date(2099, 1, 1)}, "nel futuro", None),
        ({"data_esame": date(1950, 1, 1)}, "precede la nascita", None),
        ({"paziente": "Luca Bianchi"}, None, "il nome"),
        ({"data_nascita": date(1985, 5, 14)}, None, "la data di nascita"),
        ({"codice_fiscale": None}, None, "manca il codice fiscale"),
        ({"codice_fiscale": None, "paziente": "Luca Bianchi"}, "il nome non corrisponde", None),
        ({"codice_fiscale": None, "paziente": None, "data_nascita": None}, None, "mancano il nome"),
    ],
)
def test_il_referto_e_del_paziente(diverso, motivo, avviso):
    trovato, avvisi = controlla_identita(Metadati(**GIUSTO | diverso), *ROSSI)
    assert (motivo is None and trovato is None) or motivo in trovato
    assert (avviso is None and not avvisi) or avviso in avvisi[0]


@pytest.mark.requisito("RF-IMP-07")
@pytest.mark.parametrize(
    "scritto, nome, cognome, uguale",
    [
        ("Sig.ra Anna Maria De Luca", "Anna Maria", "De Luca", True),
        ("DELUCA ANNAMARIA", "Anna Maria", "De Luca", True),
        ("Nicolò D’Àngelo", "Nicolo", "D'Angelo", True),
        ("Mario Rossini", "Mario", "Rossi", False),
        ("Rossi", "Mario", "Rossi", False),
    ],
)
def test_nomi_scritti_in_modo_diverso(scritto, nome, cognome, uguale):
    assert stesso_nome(scritto, nome, cognome) == uguale


def _referto(i, minuto=0, **altro):
    comune = {"id": i, "nome_file": f"{i}.csv", "data_esame": date(2026, 11, 10), "data_firma": None}
    return N(**comune | {"importato_il": datetime(2026, 12, 1, 9, minuto)} | altro)


def _valore(referto, v="6.9"):
    return N(
        referto_id=referto, loinc="2823-3", parametro="Potassio", operatore=None, valore=Decimal(v), unita="mmol/L"
    )


@pytest.mark.requisito("RF-IMP-07")
def test_lo_stesso_contenuto_in_due_file():
    a, b, c = _referto("a"), _referto("b", 1), _referto("c", 2)
    trovate = copie([b, a, c], [_valore("a"), _valore("b", "6.90"), _valore("c", "4.2")], [])
    assert trovate == {"b": a}
    altro_giorno = _referto("b", 1, data_esame=date(2026, 11, 11))
    assert copie([a, altro_giorno], [_valore("a"), _valore("b")], []) == {}
    frasi = [
        N(referto_id=r, numero=n, testo=t) for r in "ab" for n, t in ((2, "Non versamento."), (1, "Nodulo di 6  mm."))
    ]
    assert copie([a, b], [], frasi) == {"b": a}
    assert copie([a, b], [], []) == {}


@pytest.mark.requisito("RF-CON-05")
@pytest.mark.parametrize(
    "controllo, attesa",
    [
        ("controllo TC a 6 mesi", date(2026, 9, 12)),
        ("entro 7 giorni", date(2026, 3, 19)),
        ("ricontrollo tra tre settimane", date(2026, 4, 2)),
        ("controllo a 1 anno", date(2027, 3, 12)),
        ("controllo a 6-12 mesi", date(2026, 9, 12)),
        ("approfondimento con TC", None),
        ("controllo a breve", None),
    ],
)
def test_scadenza_di_un_controllo(controllo, attesa):
    assert scadenza(controllo, date(2026, 3, 12)) == attesa


@pytest.mark.requisito("RF-CON-05")
def test_scadenza_a_fine_mese():
    assert scadenza("a 6 mesi", date(2026, 8, 31)) == date(2027, 2, 28)
    assert scadenza("a 1 anno", date(2028, 2, 29)) == date(2029, 2, 28)
    assert scadenza("a 6 mesi", None) is None


@pytest.mark.requisito("RNF-PRI-02")
def test_altri_dati_personali_nel_testo():
    testo = (
        "Il sig. Rossi (tel. 333 1234567, m.rossi@esempio.it), inviato dal Dott. Bruno Verdi, porta il referto di "
        "BNCLCU65S03X000O. Nodulo di 6 mm, volume 0,5 ml, serie 12345678."
    )
    inviato = pseudonimizza(testo, *ROSSI[:4])
    assert len(inviato) == len(testo)
    for privato in ("Rossi", "1234567,", "rossi", "esempio", "Bruno", "Verdi", "BNCLCU"):
        assert privato not in inviato
    assert inviato.endswith("Nodulo di 6 mm, volume 0,5 ml, serie 12345678.")


@pytest.mark.requisito("RF-PAZ-01")
@pytest.mark.parametrize(
    "codice, nascita, coerente",
    [
        ("RSSMRA58E14X000T", date(1958, 5, 14), True),
        ("VRDNNA71M62X000J", date(1971, 8, 22), True),  # per le donne il giorno è aumentato di 40
        ("RSSMRAR8E14X000T", date(1958, 5, 14), True),  # cifra sostituita da una lettera
        ("RSSMRA58E14X000T", date(1958, 5, 15), False),
        ("RSSMRA58E14X000T", date(1985, 5, 14), False),
    ],
)
def test_nascita_scritta_nel_codice_fiscale(codice, nascita, coerente):
    assert nascita_nel_codice(codice, nascita) == coerente

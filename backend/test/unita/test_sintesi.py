"""Composizione della sintesi, coda di revisione, stati e controlli S1-S6."""

from datetime import date
from decimal import Decimal as D
from types import SimpleNamespace as N

import pytest

from app.dominio import coda, composizione
from app.dominio.discorsiva import DatoCitabile, dati_omessi
from app.dominio.stati import TransizioneNonAmmessa, stato_di
from app.dominio.tipi import (
    Certezza,
    EsitoConfronto,
    EsitoVerifica,
    LivelloGravita,
    Polarita,
    Sezione,
    SezioneSintesi,
    StatoCopertura,
    StatoDato,
    StatoReferto,
    StatoSintesi,
    TipoVerifica,
)

LAB = N(
    id=1,
    esame="Esami di laboratorio",
    data_esame=date(2026, 11, 14),
    stato=StatoReferto.COMPLETATA,
    dettaglio_stato=None,
)
TC = N(id=2, esame="TC addome", data_esame=date(2026, 9, 12), stato=StatoReferto.COMPLETATA, dettaglio_stato=None)
CRITICA = N(codice="LAB-K-02", versione="1.1", livello=LivelloGravita.CRITICO)
_progressivo = iter(range(1000))


def valore(parametro="Potassio", v="6.8", regole=(), fuori=True, verifiche=()):
    return N(
        id=next(_progressivo),
        parametro=parametro,
        valore=D(v),
        operatore=None,
        unita="mmol/L",
        range_min=D("3.5"),
        range_max=D("5.0"),
        fuori_intervallo=fuori,
        regole=list(regole),
        verifiche=list(verifiche),
        stato=StatoDato.VERIFICATO,
        referto=LAB,
        riga=1,
    )


def reperto(
    entita="lesioni focali epatiche",
    polarita=Polarita.PRESENTE,
    certezza=Certezza.CERTO,
    confronto=None,
    follow_up=None,
    verifiche=(),
):
    return N(
        id=next(_progressivo),
        entita=entita,
        sede=None,
        polarita=polarita,
        certezza=certezza,
        confronto=confronto,
        data_confronto=None,
        follow_up=follow_up,
        verifiche=list(verifiche),
        stato=StatoDato.VERIFICATO,
        referto=TC,
        frase=N(numero=1, referto=TC),
    )


def fallita(tipo, dettaglio="motivo"):
    return N(
        tipo=tipo,
        esito=EsitoVerifica.DISCORDANZA if tipo == TipoVerifica.V3 else EsitoVerifica.FALLITA,
        dettaglio=dettaglio,
    )


def frase(copertura, sezione):
    return N(
        id=next(_progressivo), copertura=copertura, sezione=sezione, dettaglio_copertura=None, referto=TC, numero=3
    )


@pytest.mark.requisito("RF-SIN-03", "RF-GRA-03")
def test_riga_di_un_valore_critico():
    (riga,) = composizione.righe_valore(valore(regole=[CRITICA]))
    assert riga.testo == "Critico: potassio 6,8 mmol/L (14/11/2026), regola LAB-K-02 v1.1"


@pytest.mark.requisito("RF-SIN-03")
def test_riga_di_un_reperto_assente():
    (riga,) = composizione.righe_reperto(reperto(polarita=Polarita.ASSENTE))
    assert riga.testo == "Assente: lesioni focali epatiche (TC addome del 12/09/2026)"


@pytest.mark.requisito("RF-SIN-01", "RF-SIN-02", "RNF-MAN-03")
def test_sette_sezioni_nell_ordine_previsto():
    reperti = [
        reperto(follow_up="controllo a 6 mesi"),
        reperto(confronto=EsitoConfronto.NUOVO),
        reperto(certezza=Certezza.POSSIBILE),
        reperto(polarita=Polarita.ASSENTE),
    ]
    righe = composizione.componi([valore("Sodio"), valore(regole=[CRITICA])], reperti)
    assert list(dict.fromkeys(r.sezione for r in righe)) == list(SezioneSintesi)


def test_un_dato_forse_inventato_entra_solo_dopo_la_decisione():
    sospetto = reperto(verifiche=[fallita(TipoVerifica.V1)])
    assert composizione.componi([], [sospetto]) == []
    assert len(composizione.componi([], [sospetto], decisi={sospetto.id})) == 1
    assert composizione.componi([], [sospetto], non_pertinenti={sospetto.id}) == []


@pytest.mark.requisito("RF-REV-01", "RF-REV-02")
def test_coda_con_le_sette_classi_in_ordine():
    dati = {
        1: valore(regole=[CRITICA]),
        2: reperto(verifiche=[fallita(TipoVerifica.V3)]),
        4: reperto(confronto=EsitoConfronto.AUMENTATO),
        5: reperto(certezza=Certezza.PROBABILE),
        6: reperto(follow_up="controllo a 6 mesi"),
    }
    frasi = {
        3: frase(StatoCopertura.PARZIALE, Sezione.CONCLUSIONI),
        7: frase(StatoCopertura.NON_COPERTA, Sezione.REPERTI),
    }
    normale = valore("Sodio", "5.4", verifiche=[N(tipo=TipoVerifica.L1, esito=EsitoVerifica.SUPERATA, dettaglio=None)])
    elementi = coda.costruisci_coda(
        [normale, dati[1]],
        [dati[6], dati[5], dati[4], dati[2]],
        [frasi[7], frasi[3], frase(StatoCopertura.COPERTA, Sezione.REPERTI)],
        [LAB, TC],
        set(),
    )
    assert [e.priorita for e in elementi] == [1, 2, 3, 4, 5, 6, 7]
    assert normale not in [e.dato for e in elementi]  # fuori intervallo, ma senza controlli falliti


@pytest.mark.requisito("RF-REV-01")
def test_un_dato_con_piu_motivi_compare_una_volta():
    (e,) = coda.costruisci_coda([valore(regole=[CRITICA], verifiche=[fallita(TipoVerifica.L4)])], [], [], [], set())
    assert e.priorita == 1 and "LAB-K-02" in e.motivo and "L4" in e.motivo


@pytest.mark.requisito("RF-REV-01")
@pytest.mark.parametrize("stato", [StatoReferto.NON_INTERPRETATO, StatoReferto.ERRORE, StatoReferto.ALTERATO])
def test_referti_da_segnalare(stato):
    (e,) = coda.costruisci_coda([], [], [], [N(id=9, stato=stato, dettaglio_stato=None, data_esame=None)], set())
    assert e.priorita == 2


@pytest.mark.requisito("RF-REV-08", "RF-REV-09", "RF-SIN-06")
def test_transizioni_ammesse():
    s = StatoSintesi
    assert stato_di(s.IN_ELABORAZIONE).completa(True) == s.DA_VERIFICARE
    assert stato_di(s.IN_ELABORAZIONE).completa(False) == s.ERRORE_ELABORAZIONE
    assert stato_di(s.DA_VERIFICARE).apri_coda() == s.IN_VERIFICA
    assert stato_di(s.IN_VERIFICA).conferma(0) == s.VERIFICATA
    for stato in (s.IN_ELABORAZIONE, s.DA_VERIFICARE, s.IN_VERIFICA, s.VERIFICATA, s.ERRORE_ELABORAZIONE):
        assert stato_di(stato).rendi_obsoleta() == s.OBSOLETA


@pytest.mark.requisito("RF-REV-08")
@pytest.mark.parametrize("stato", [x for x in StatoSintesi if x != StatoSintesi.IN_VERIFICA])
def test_conferma_solo_da_in_verifica(stato):
    with pytest.raises(TransizioneNonAmmessa):
        stato_di(stato).conferma(0)


@pytest.mark.requisito("RF-REV-08")
def test_conferma_rifiutata_con_decisioni_mancanti():
    with pytest.raises(TransizioneNonAmmessa, match="2 elementi"):
        stato_di(StatoSintesi.IN_VERIFICA).conferma(2)


def citabile(dato, riga, verificato=True, andamento=None):
    return DatoCitabile("D1", [riga], dato, verificato, andamento)


POSSIBILE = citabile(
    reperto("versamento pleurico", certezza=Certezza.POSSIBILE),
    "Possibile: versamento pleurico (RX torace del 14/11/2026)",
)
NEGATO = citabile(reperto(polarita=Polarita.ASSENTE), "Assente: lesioni focali epatiche (TC addome del 12/09/2026)")
K_CRITICO = citabile(
    valore(regole=[CRITICA]),
    "Critico: potassio 6,8 mmol/L (14/11/2026), regola LAB-K-02 v1.1",
    andamento=EsitoConfronto.AUMENTATO,
)
SODIO = citabile(valore("Sodio", "134"), "Fuori intervallo (basso): sodio 134 mmol/L (14/11/2026)")
K_ALTO = citabile(valore("Potassio", "5.4"), "Fuori intervallo (alto): potassio 5,4 mmol/L (13/11/2026)")
CALCIO_BASSO = citabile(valore("Calcio", "2.9"), "Fuori intervallo (basso): calcio 2,9 mmol/L (13/11/2026)")


@pytest.mark.requisito("RF-SIN-08", "RNF-SAF-02")
@pytest.mark.parametrize(
    "testo, citati, falliti",
    [
        ("Non si rilevano lesioni focali epatiche.", [NEGATO], []),
        ("Potassio critico: 6,8 mmol/L, in aumento.", [K_CRITICO], []),
        ("Possibile versamento pleurico.", [POSSIBILE], []),
        ("Il quadro è regolare.", [], ["S1"]),
        ("Potassio 6,9 mmol/L.", [K_CRITICO], ["S2"]),
        ("Potassio 6,8 mg/dL.", [K_CRITICO], ["S2"]),
        ("È presente versamento pleurico.", [POSSIBILE], ["S3"]),
        ("Sono presenti lesioni focali epatiche.", [NEGATO], ["S3"]),
        ("Non si rilevano lesioni focali epatiche né polmonite.", [NEGATO], ["S4"]),
        ("Sodio gravemente ridotto, urgente: 134 mmol/L.", [SODIO], ["S5", "S6"]),
        ("Sodio 134 mmol/L, in aumento.", [SODIO], ["S6"]),
        ("È alto il potassio, 5,4 mmol/L, mentre è basso il calcio, 2,9 mmol/L.", [K_ALTO, CALCIO_BASSO], []),
        ("Il potassio è 2,9 mmol/L e il calcio 5,4 mmol/L.", [K_ALTO, CALCIO_BASSO], ["S2"]),  # valori scambiati
        ("Sono alti il potassio, 5,4 mmol/L, e il calcio, 2,9 mmol/L.", [K_ALTO, CALCIO_BASSO], ["S2"]),
        ("Il potassio è basso: 5,4 mmol/L.", [K_ALTO], ["S2"]),
        ("Il potassio è critico, 6,8 mmol/L: serve una terapia.", [K_CRITICO], ["S7"]),
        ("Il potassio è 6,8 mmol/L, a causa dei farmaci.", [K_CRITICO], ["S7"]),
        ("Il potassio è 6,8 mmol/L, del tutto normale.", [K_CRITICO], ["S7"]),
        ("Possibile versamento pleurico di sedici mm.", [POSSIBILE], ["S2"]),
    ],
)
def test_controlli_sulle_frasi_discorsive(conf, testo, citati, falliti):
    assert conf.discorsiva.controlla(testo, citati) == falliti


@pytest.mark.requisito("RF-SIN-08")
def test_un_dato_importante_non_si_puo_omettere():
    critico = DatoCitabile("D1", ["Critico: ..."], valore(), True, critico=True)
    controllo = DatoCitabile("D2", ["Follow-up: ..."], reperto("nodulo"), True, follow_up="controllo TC a 6 mesi")
    altro = DatoCitabile("D3", ["Presente: ..."], reperto("cisti"), True)
    tutti = [critico, controllo, altro]
    completo = [("Il potassio è 6,8 mmol/L.", [critico]), ("Per il nodulo, controllo TC a 6 mesi.", [controllo])]
    assert dati_omessi(tutti, completo) == []
    assert dati_omessi(tutti, []) == [critico, controllo]
    # citare il codice senza scrivere il valore o la scadenza non basta
    vaghe = [("Il potassio è critico.", [critico]), ("È presente un nodulo.", [controllo])]
    assert dati_omessi(tutti, vaghe) == [critico, controllo]


@pytest.mark.requisito("RF-SIN-08")
def test_parole_che_non_vengono_dai_dati(conf):
    righe = ["Presente: nodulo di 6 mm al lobo superiore destro (TC torace del 15/11/2026)"]
    accettata = "La TC torace del 15/11/2026 mostra un nodulo di 6 mm al lobo superiore destro."
    assert conf.discorsiva.parole_nuove(accettata, righe) == []
    assert conf.discorsiva.parole_nuove("È presente un nodulo spiculato di 6 mm.", righe) == ["spiculato"]

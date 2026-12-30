"""Composizione della sintesi strutturata, senza servizio IA (RF-SIN-01, RF-SIN-02, RF-SIN-03).

Le righe seguono modelli fissi, quindi la sintesi non può invertire una negazione né aggiungere
conclusioni. Valori e reperti sono letti per attributo: le funzioni non conoscono il database."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .gravita import posizione_nell_intervallo
from .tipi import Certezza, EsitoVerifica, LivelloGravita, Polarita, SezioneSintesi, StatoDato, TipoVerifica

# Un dato con uno di questi controlli falliti potrebbe essere inventato o letto male: entra nella
# sintesi solo dopo una decisione del medico. Gli altri compaiono subito, con la segnalazione.
_BLOCCANTI = {TipoVerifica.V1, TipoVerifica.V2, TipoVerifica.L2, TipoVerifica.L3}

# Eccezione: se manca solo l'esame di confronto (RF-VER-03), il reperto in sé è attribuito bene.
MANCA_CONFRONTO = "l'esame di confronto non è presente nel fascicolo"


@dataclass
class RigaSintesi:
    sezione: SezioneSintesi
    testo: str
    dati: list


def data_it(giorno: date | None) -> str:
    return f"{giorno:%d/%m/%Y}" if giorno else "data non indicata"


def numero_it(valore: Decimal) -> str:
    return f"{valore:f}".replace(".", ",")


def minuscolo(testo: str) -> str:
    """«Potassio» diventa «potassio», ma «ALT» e «TC del torace» restano come sono."""
    return testo[0].lower() + testo[1:] if len(testo) > 1 and testo[1].islower() else testo


def risultato(v) -> str:
    unita = "" if v.unita == v.parametro else f" {v.unita}"
    return f"{minuscolo(v.parametro)} {f'{v.operatore} ' if v.operatore else ''}{numero_it(v.valore)}{unita}"


def _regola(r) -> str:
    return f"regola {r.codice} v{r.versione}"


def origine(d) -> str:
    return f"({d.referto.esame or 'referto'} del {data_it(d.referto.data_esame)})"


def reperto_breve(r) -> str:
    return minuscolo(r.entita) + (f", {r.sede}" if r.sede and r.sede.lower() not in r.entita.lower() else "")


def bloccato(dato) -> bool:
    """Vero se una verifica fallita impedisce di mostrare il dato prima della decisione del medico."""
    return any(
        v.tipo in _BLOCCANTI and v.esito == EsitoVerifica.FALLITA and v.dettaglio != MANCA_CONFRONTO
        for v in dato.verifiche
    )


def _solo_follow_up(r) -> bool:
    """La frase nomina solo l'esame consigliato: «rivalutazione ecografica entro 7 giorni»."""
    return bool(r.follow_up) and r.follow_up.lower().startswith(r.entita.lower())


def _riferimento(v) -> str:
    """Da quale misura è cambiato il valore: lo indica la classificazione, che ha tutte le misure precedenti."""
    prima = getattr(v, "riferimento", None)
    return f" da {numero_it(prima[0].valore)} del {data_it(prima[1])}" if prima else ""


def righe_valore(v) -> list[RigaSintesi]:
    critiche = [r for r in v.regole if r.livello == LivelloGravita.CRITICO]
    variazioni = [r for r in v.regole if r.livello == LivelloGravita.VARIAZIONE_RILEVANTE]
    base = f"{risultato(v)} ({data_it(v.referto.data_esame)})"
    da = _riferimento(v)
    coda = "".join(f"; variazione rilevante{da}, {_regola(r)}" for r in variazioni)
    if critiche:
        return [
            RigaSintesi(
                SezioneSintesi.VALORI_CRITICI, f"Critico: {base}, {', '.join(_regola(r) for r in critiche)}{coda}", [v]
            )
        ]
    if v.fuori_intervallo:
        verso = {"H": "alto", "L": "basso"}[posizione_nell_intervallo(v)]
        return [RigaSintesi(SezioneSintesi.VALORI_FUORI_INTERVALLO, f"Fuori intervallo ({verso}): {base}{coda}", [v])]
    if variazioni:
        return [
            RigaSintesi(
                SezioneSintesi.VALORI_FUORI_INTERVALLO,
                f"Variazione rilevante: {base}{da}, {', '.join(_regola(r) for r in variazioni)}",
                [v],
            )
        ]
    return []


def righe_reperto(r) -> list[RigaSintesi]:
    righe, breve, da = [], reperto_breve(r), origine(r)
    if not _solo_follow_up(r):
        if r.certezza != Certezza.CERTO:
            assenza = "" if r.polarita == Polarita.PRESENTE else ", assenza"
            righe.append(
                RigaSintesi(SezioneSintesi.REPERTI_INCERTI, f"{r.certezza.capitalize()}{assenza}: {breve} {da}", [r])
            )
        elif r.polarita == Polarita.PRESENTE:
            righe.append(RigaSintesi(SezioneSintesi.REPERTI_PRESENTI, f"Presente: {breve} {da}", [r]))
        else:
            righe.append(RigaSintesi(SezioneSintesi.REPERTI_ESCLUSI, f"Assente: {breve} {da}", [r]))
    if r.confronto:
        rispetto = f", rispetto all'esame del {data_it(r.data_confronto)}" if r.data_confronto else ""
        righe.append(RigaSintesi(SezioneSintesi.CONFRONTI, f"{r.confronto.capitalize()}: {breve}{rispetto} {da}", [r]))
    if r.follow_up:
        per = "" if _solo_follow_up(r) else f", per {breve}"
        righe.append(RigaSintesi(SezioneSintesi.FOLLOW_UP, f"Follow-up: {minuscolo(r.follow_up)}{per} {da}", [r]))
    return righe


def componi(
    valori: list, reperti: list, decisi: set = frozenset(), non_pertinenti: set = frozenset()
) -> list[RigaSintesi]:
    """decisi e non_pertinenti: identificativi dei dati su cui il medico ha già deciso."""

    def ammesso(d) -> bool:
        return d.stato != StatoDato.SOSTITUITO and d.id not in non_pertinenti and (d.id in decisi or not bloccato(d))

    def recente(d):
        return -(d.referto.data_esame or date.min).toordinal(), str(d.referto.id)

    righe = [r for v in sorted(filter(ammesso, valori), key=lambda v: (*recente(v), v.riga)) for r in righe_valore(v)]
    righe += [
        r
        for x in sorted(filter(ammesso, reperti), key=lambda x: (*recente(x), x.frase.numero))
        for r in righe_reperto(x)
    ]
    ordine = list(SezioneSintesi)
    return sorted(righe, key=lambda r: ordine.index(r.sezione))  # l'ordinamento è stabile

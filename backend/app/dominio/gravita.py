"""Controlli L1-L5 e regole di gravità sui valori di laboratorio (SR 4.1, RF-LAB-04, RF-GRA)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import NamedTuple, Protocol

from .dizionario import Dizionario
from .tipi import EsitoControllo, EsitoVerifica, LivelloGravita, RigaLaboratorio, StatoRegola, TipoVerifica

OK, NO = EsitoVerifica.SUPERATA, EsitoVerifica.FALLITA


class Valore(Protocol):
    loinc: str | None
    operatore: str | None
    valore: Decimal
    unita: str


class Regola(Protocol):
    codice: str
    versione: str
    loinc: str
    unita: str | None
    sotto: Decimal | None
    sopra: Decimal | None
    variazione: Decimal | None
    variazione_relativa: bool | None
    entro_giorni: int | None
    livello: LivelloGravita
    stato: StatoRegola


def posizione_nell_intervallo(v) -> str | None:
    """Restituisce «H», «L», None (nella norma) oppure «?» quando un risultato come «< 3»
    non permette di decidere."""
    minimo, massimo = v.range_min, v.range_max
    if v.operatore in ("<", "<="):
        if minimo is not None and (v.valore < minimo or (v.valore == minimo and v.operatore == "<")):
            return "L"
        dubbio = (massimo is not None and v.valore > massimo) or minimo is not None
        return "?" if dubbio else None
    if v.operatore in (">", ">="):
        if massimo is not None and (v.valore > massimo or (v.valore == massimo and v.operatore == ">")):
            return "H"
        dubbio = (minimo is not None and v.valore < minimo) or massimo is not None
        return "?" if dubbio else None
    if massimo is not None and v.valore > massimo:
        return "H"
    if minimo is not None and v.valore < minimo:
        return "L"
    return None


def controlli_laboratorio(
    r: RigaLaboratorio, laboratorio: str | None, dizionario: Dizionario, intervalli: dict[str, dict[str, list]]
) -> list[EsitoControllo]:
    """Applica L1-L5. Un controllo che non si può valutare (per esempio la plausibilità di un parametro
    sconosciuto) non viene riportato: il motivo è già nel controllo fallito."""
    esiti = [
        EsitoControllo(TipoVerifica.L1, OK)
        if r.riga_coerente
        else EsitoControllo(TipoVerifica.L1, NO, "la riga non ha le colonne previste dal modello di lettura")
    ]
    parametro = dizionario.per_loinc.get(r.loinc)
    if parametro is None:
        esiti.append(EsitoControllo(TipoVerifica.L2, NO, f"«{r.parametro}» non corrisponde a un codice del dizionario"))
    elif r.unita not in parametro.unita_ammesse:
        esiti.append(EsitoControllo(TipoVerifica.L2, NO, f"unità «{r.unita}» non ammessa per {parametro.nome}"))
    else:
        esiti.append(EsitoControllo(TipoVerifica.L2, OK))
        minimo, massimo = parametro.unita_ammesse[r.unita]
        esiti.append(
            EsitoControllo(TipoVerifica.L3, OK)
            if minimo <= r.valore <= massimo
            else EsitoControllo(
                TipoVerifica.L3, NO, f"valore fuori dai limiti plausibili ({minimo}-{massimo} {r.unita})"
            )
        )
    if parametro is not None:
        attesi = intervalli.get(laboratorio or "", {}).get(parametro.loinc)
        if attesi is None:
            esiti.append(
                EsitoControllo(
                    TipoVerifica.L4,
                    NO,
                    f"nessun intervallo registrato per «{laboratorio or 'laboratorio non indicato'}»",
                )
            )
        elif [r.range_min, r.range_max] in attesi:
            esiti.append(EsitoControllo(TipoVerifica.L4, OK))
        else:
            esiti.append(
                EsitoControllo(
                    TipoVerifica.L4, NO, "l'intervallo stampato è diverso da quello registrato per il laboratorio"
                )
            )
    segno = posizione_nell_intervallo(r)
    if segno == "?":
        esiti.append(
            EsitoControllo(
                TipoVerifica.L5, NO, f"con «{r.operatore} {r.valore}» non si può stabilire se è nell'intervallo"
            )
        )
    elif segno == r.flag_lab:
        esiti.append(EsitoControllo(TipoVerifica.L5, OK))
    else:
        nomi = {"H": "alto", "L": "basso", None: "nella norma"}
        esiti.append(
            EsitoControllo(TipoVerifica.L5, NO, f"il referto indica {nomi[r.flag_lab]}, il confronto dà {nomi[segno]}")
        )
    return esiti


def _versione(regola: Regola) -> tuple[int, ...]:
    return tuple(int(p) for p in regola.versione.split("."))


def regole_in_vigore(regole) -> list:
    """Per ogni codice, l'ultima versione approvata. Le proposte non si applicano (RF-GRA-06)."""
    migliori: dict[str, Regola] = {}
    for r in regole:
        if r.stato == StatoRegola.APPROVATA and (
            r.codice not in migliori or _versione(r) > _versione(migliori[r.codice])
        ):
            migliori[r.codice] = r
    return sorted(migliori.values(), key=lambda r: r.codice)


def _supera_soglia(v: Valore, r: Regola) -> bool:
    """Con un risultato come «< 2,5» la regola scatta solo se vale per ogni valore possibile."""
    if v.operatore in ("<", "<="):
        return r.sotto is not None and (v.valore < r.sotto or (v.valore == r.sotto and v.operatore == "<"))
    if v.operatore in (">", ">="):
        return r.sopra is not None and (v.valore > r.sopra or (v.valore == r.sopra and v.operatore == ">"))
    return (r.sotto is not None and v.valore < r.sotto) or (r.sopra is not None and v.valore > r.sopra)


class Classificazione(NamedTuple):
    regole: list  # regole soddisfatte dal valore
    unita_diversa: bool  # una regola ha un'altra unità: nessuna conversione (RF-GRA-04)
    riferimento: tuple[Valore, date] | None  # la misura precedente da cui il valore è cambiato di più


def _variazione(v: Valore, giorno: date, precedenti: list[tuple[Valore, date]], r: Regola):
    """La misura, tra quelle nei giorni previsti dalla regola, da cui il valore è cambiato di più oltre la
    soglia. Guardare solo l'ultima lascerebbe passare un calo lento: 14, 12,1, 10,2 e 8,3 in tre giorni."""
    trovate = []
    for prima, quando in precedenti:
        if prima.unita != v.unita or prima.operatore or not 0 <= (giorno - quando).days <= r.entro_giorni:
            continue
        scarto = abs(v.valore - prima.valore)
        if r.variazione_relativa:
            if not prima.valore:
                continue
            scarto = scarto / prima.valore
        if scarto > r.variazione:
            trovate.append((scarto, (prima, quando)))
    return max(trovate, key=lambda t: t[0])[1] if trovate else None


def classifica(v: Valore, giorno: date, precedenti: list[tuple[Valore, date]], regole) -> Classificazione:
    """precedenti: le misure dello stesso parametro nei referti anteriori, con la loro data."""
    applicate, unita_diversa, riferimento = [], False, None
    for r in (r for r in regole if r.loinc == v.loinc):
        if r.unita is not None and r.unita != v.unita:
            unita_diversa = True
        elif r.livello == LivelloGravita.CRITICO:
            if _supera_soglia(v, r):
                applicate.append(r)
        elif not v.operatore and (trovata := _variazione(v, giorno, precedenti, r)):
            applicate.append(r)
            riferimento = riferimento or trovata
    return Classificazione(applicate, unita_diversa, riferimento)

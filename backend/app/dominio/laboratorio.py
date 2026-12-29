"""Parser deterministico dei referti di laboratorio (RF-LAB-01, RF-LAB-02, RF-LAB-03).

L'LLM non è coinvolto (decisione D2). Ogni formato ha una strategia di lettura guidata da un modello
in config/modelli-lettura; un formato non previsto non viene indovinato."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect

from .dizionario import Dizionario
from .etichette import Etichette, leggi_data
from .tipi import Metadati, RigaLaboratorio, TabellaLaboratorio

ROMA = ZoneInfo("Europe/Rome")
# Lunghezze massime ammesse dal database: una cella più lunga non è un nome di esame né un'unità.
_LUNGHEZZE = {"parametro": 200, "unita": 40}
_CIFRE_MASSIME = 12


class FormatoNonRiconosciuto(Exception):
    """Il file non corrisponde a nessun modello di lettura."""


def decodifica(contenuto: bytes) -> str:
    """UTF-8, UTF-16 con la sua firma (esportazioni di Excel) oppure Windows-1252."""
    if contenuto.startswith((b"\xff\xfe", b"\xfe\xff")):
        testo = contenuto.decode("utf-16", errors="replace")
    else:
        try:
            testo = contenuto.decode("utf-8-sig")
        except UnicodeDecodeError:
            testo = contenuto.decode("cp1252", errors="replace")
    return testo.replace("\x00", "")  # il database non accetta il carattere nullo


def leggi_pagine(contenuto: bytes) -> tuple[str, list[tuple[int, list[list[str]]]]]:
    """Testo e tabelle di un PDF, con il motivo quando il file non si può aprire."""
    try:
        with pdfplumber.open(io.BytesIO(contenuto)) as pdf:
            testo = "\f".join(p.extract_text() or "" for p in pdf.pages)
            tabelle = [
                (p.page_number, [[_pulita(c) for c in r] for r in t]) for p in pdf.pages for t in p.extract_tables()
            ]
    except Exception as e:  # noqa: BLE001 - la libreria solleva eccezioni di molti tipi sui file rovinati
        protetto = any(isinstance(x, PDFPasswordIncorrect) for x in (e, e.__cause__, e.__context__, *e.args))
        motivo = "il PDF è protetto da una password" if protetto else "il PDF è danneggiato e non si può leggere"
        raise FormatoNonRiconosciuto(motivo) from e
    return testo.replace("\x00", ""), tabelle


def _etichette(modello: dict) -> Etichette:
    altri = modello.get("altri_nomi", {})
    return Etichette({campo: [nome, *altri.get(campo, [])] for campo, nome in modello["metadati"].items()})


def _pulita(cella: str | None) -> str:
    return (cella or "").replace("\n", " ").replace("\x00", "").strip()


class ParserLaboratorio:
    def __init__(self, modelli: list[dict], dizionario: Dizionario):
        self._modelli = modelli
        self._dizionario = dizionario

    # -------------------------------------------------------------- CSV
    def leggi_csv(self, contenuto: bytes) -> TabellaLaboratorio:
        righe_testo = decodifica(contenuto).splitlines()
        for modello in (m for m in self._modelli if m["formato"] == "CSV"):
            try:
                righe = [[c.strip() for c in r] for r in csv.reader(righe_testo, delimiter=modello["separatore"])]
            except csv.Error as e:
                raise FormatoNonRiconosciuto("il file CSV contiene una cella troppo lunga") from e
            posizione = self._trova_intestazione(righe, modello)
            if posizione is None:
                continue
            etichette = _etichette(modello)
            coppie = [(etichette.campo(r[0]), r[1]) for r in righe[:posizione] if len(r) >= 2]
            metadati = self._metadati({campo: valore for campo, valore in coppie if campo})
            dati = [r for r in righe[posizione + 1 :] if any(r)]
            return self._interpreta([(i, None, r) for i, r in enumerate(dati, 1)], metadati, modello)
        raise FormatoNonRiconosciuto("le colonne non corrispondono a nessun modello di lettura CSV")

    # -------------------------------------------------------------- PDF
    def leggi_pdf(self, contenuto: bytes) -> TabellaLaboratorio:
        testo, tabelle = leggi_pagine(contenuto)
        for modello in (m for m in self._modelli if m["formato"] == "PDF"):
            celle: list[tuple[int, int | None, list[str]]] = []
            trovata = False
            for pagina, tabella in tabelle:
                posizione = self._trova_intestazione(tabella, modello)
                if posizione is None and not trovata:
                    continue
                trovata = True  # le pagine successive possono continuare la tabella senza ripetere i titoli
                for riga in tabella[0 if posizione is None else posizione + 1 :]:
                    if any(riga):
                        celle.append((len(celle) + 1, pagina, riga))
            if trovata:
                etichette, valori = _etichette(modello), {}
                for riga in testo.splitlines():
                    valori |= etichette.trova(riga)
                metadati = self._metadati(valori)
                return self._interpreta(celle, metadati, modello)
        raise FormatoNonRiconosciuto(
            "il PDF non contiene né una tabella di laboratorio prevista né i titoli Reperti o Conclusioni"
        )

    # -------------------------------------------------------------- FHIR
    def leggi_fhir(self, contenuto: bytes) -> TabellaLaboratorio:
        """Risorsa Observation di HL7 FHIR R5, oppure Bundle di Observation (RNF-COM-01)."""
        try:
            radice = json.loads(decodifica(contenuto).replace("\\u0000", ""), parse_float=Decimal, parse_int=Decimal)
        except (json.JSONDecodeError, RecursionError) as e:
            raise FormatoNonRiconosciuto("il file non è un JSON valido") from e
        try:
            return self._leggi_osservazioni(radice)
        except (AttributeError, TypeError, KeyError, IndexError, InvalidOperation) as e:
            raise FormatoNonRiconosciuto("la risorsa FHIR non ha la struttura prevista per Observation") from e

    def _leggi_osservazioni(self, radice) -> TabellaLaboratorio:
        tipo = radice.get("resourceType") if isinstance(radice, dict) else None
        if tipo == "Observation":
            risorse = [radice]
        elif tipo == "Bundle":
            risorse = [v.get("resource") or {} for v in radice.get("entry") or []]
        else:
            raise FormatoNonRiconosciuto("il JSON non è una risorsa FHIR Observation")
        risorse = [r for r in risorse if r.get("resourceType") == "Observation"]
        if not risorse:
            raise FormatoNonRiconosciuto("il file non contiene risorse Observation")
        intestazioni = [self._metadati_fhir(r) for r in risorse]
        if len({(m.codice_fiscale, m.data_esame) for m in intestazioni}) > 1:
            raise FormatoNonRiconosciuto("le risorse riguardano pazienti o date diverse")

        titoli = ["Esame", "LOINC", "Valore", "Unità", "Minimo", "Massimo", "Indicatore"]
        tabella = TabellaLaboratorio(intestazioni[0], titoli, [])
        for numero, r in enumerate(risorse, 1):
            codifiche = {c.get("system"): c for c in r.get("code", {}).get("coding", [])}
            loinc = codifiche.get("http://loinc.org", {})
            nome = r.get("code", {}).get("text") or loinc.get("display") or ""
            q = r.get("valueQuantity") or {}
            limiti = (r.get("referenceRange") or [{}])[0]
            basso, alto = (self._limite(limiti.get(k)) for k in ("low", "high"))
            segni = [c.get("code") for i in r.get("interpretation", []) for c in i.get("coding", [])]
            segno = "H" if {"H", "HH"} & set(segni) else "L" if {"L", "LL"} & set(segni) else None
            unita = q.get("unit") or q.get("code") or ""
            operatore = q.get("comparator")
            tabella.celle.append(
                (
                    numero,
                    None,
                    [
                        nome,
                        loinc.get("code") or "",
                        f"{operatore or ''}{q.get('value', '')}",
                        unita,
                        str(basso if basso is not None else ""),
                        str(alto if alto is not None else ""),
                        segno or "",
                    ],
                )
            )
            if (
                r.get("status") not in ("final", "amended", "corrected")
                or not self._credibile(q.get("value"), nome, unita)
                or operatore not in (None, "<", "<=", ">", ">=")
            ):
                continue  # risultato non definitivo o senza un numero leggibile: la riga risulterà non letta
            parametro = self._dizionario.per_loinc.get(loinc.get("code"))
            tabella.valori.append(
                RigaLaboratorio(
                    riga=numero,
                    pagina=None,
                    parametro=nome or (parametro.nome if parametro else "?"),
                    loinc=parametro.loinc if parametro else None,
                    operatore=operatore,
                    valore=q["value"],
                    unita=self._dizionario.normalizza_unita(unita),
                    range_min=basso,
                    range_max=alto,
                    flag_lab=segno,
                    riga_coerente=bool(nome and unita and (basso is not None or alto is not None)),
                )
            )
        return tabella

    @staticmethod
    def _limite(estremo: dict | None) -> Decimal | None:
        valore = (estremo or {}).get("value")
        return None if valore is None else Decimal(valore)

    @staticmethod
    def _credibile(valore, parametro: str, unita: str) -> bool:
        """Un numero finito con un ordine di grandezza da laboratorio, e testi che non sono intere frasi."""
        return (
            isinstance(valore, Decimal)
            and valore.is_finite()
            and abs(valore.adjusted()) <= _CIFRE_MASSIME
            and len(parametro) <= _LUNGHEZZE["parametro"]
            and len(unita) <= _LUNGHEZZE["unita"]
        )

    @staticmethod
    def _metadati_fhir(r: dict) -> Metadati:
        def quando(testo, tipo):
            try:
                valore = datetime.fromisoformat(testo)
            except (TypeError, ValueError):
                return None
            if valore.tzinfo:  # «23:30Z» in Italia è già il giorno dopo
                valore = valore.astimezone(ROMA).replace(tzinfo=None)
            return valore.date() if tipo is date else valore

        esecutori = r.get("performer", [])
        organizzazioni = [e.get("display") for e in esecutori if e.get("type") == "Organization"]
        persone = [e.get("display") for e in esecutori if e.get("type") != "Organization"]
        soggetto = r.get("subject", {})
        return Metadati(
            paziente=soggetto.get("display"),
            codice_fiscale=soggetto.get("identifier", {}).get("value"),
            esame="Esami di laboratorio",
            data_esame=quando(r.get("effectiveDateTime"), date),
            data_firma=quando(r.get("issued"), datetime),
            autore=next(iter(persone), None),
            laboratorio=next(iter(organizzazioni), None),
        )

    # -------------------------------------------------------------- parti comuni
    @staticmethod
    def _trova_intestazione(righe: list[list[str]], modello: dict) -> int | None:
        attesa = [c["intestazione"].lower() for c in modello["colonne"]]
        return next((i for i, r in enumerate(righe) if [c.lower() for c in r] == attesa), None)

    @staticmethod
    def _metadati(valori: dict[str, str]) -> Metadati:
        esame, firma, nascita = (leggi_data(valori.get(c)) for c in ("data_esame", "data_firma", "data_nascita"))
        return Metadati(
            **{c: valori.get(c) for c in ("paziente", "codice_fiscale", "autore", "laboratorio")},
            esame="Esami di laboratorio",
            data_nascita=nascita and nascita.date(),
            data_esame=esame and esame.date(),
            data_firma=firma,
        )

    def _interpreta(self, celle, metadati: Metadati, modello: dict) -> TabellaLaboratorio:
        campi = [c["campo"] for c in modello["colonne"]]
        tabella = TabellaLaboratorio(metadati, [c["intestazione"] for c in modello["colonne"]], celle)
        decimale = modello["numeri"]["decimale"]
        for riga, pagina, valori in celle:
            c = dict(zip(campi, valori + [""] * len(campi), strict=False))
            operatore, numero = self._numero(c["valore"], decimale)
            if not c["parametro"] or not self._credibile(numero, c["parametro"], c["unita"]):
                continue  # riga non letta: la segnala il controllo di completezza (RF-LAB-02)
            if "intervallo" in c:
                minimo, massimo, letto = self._intervallo(c["intervallo"], decimale)
            else:
                (_, minimo), (_, massimo) = self._numero(c["minimo"], decimale), self._numero(c["massimo"], decimale)
                letto = minimo is not None or massimo is not None
            segno = c["indicatore"].lower()
            flag = next(
                (
                    s
                    for s, chiave in (("H", "alto"), ("L", "basso"))
                    if segno in [x.lower() for x in modello["indicatori"][chiave]]
                ),
                None,
            )
            parametro = self._dizionario.trova(c["parametro"])
            if c.get("loinc") and (parametro is None or parametro.loinc != c["loinc"]):
                parametro = None  # nome e codice non concordano: fallirà L2
            coerente = len(valori) == len(campi) and bool(c["unita"]) and letto and (flag is not None or not segno)
            tabella.valori.append(
                RigaLaboratorio(
                    riga=riga,
                    pagina=pagina,
                    parametro=c["parametro"],
                    loinc=parametro.loinc if parametro else None,
                    operatore=operatore,
                    valore=numero,
                    unita=self._dizionario.normalizza_unita(c["unita"]),
                    range_min=minimo,
                    range_max=massimo,
                    flag_lab=flag,
                    riga_coerente=coerente,
                )
            )
        return tabella

    @staticmethod
    def _numero(testo: str, decimale: str) -> tuple[str | None, Decimal | None]:
        testo = testo.strip().replace("≤", "<=").replace("≥", ">=")
        m = re.fullmatch(rf"([<>]=?)?\s*(\d+(?:{re.escape(decimale)}\d+)?)", testo)
        if not m:
            return None, None
        try:
            return m[1], Decimal(m[2].replace(decimale, "."))
        except InvalidOperation:
            return None, None

    def _intervallo(self, testo: str, decimale: str) -> tuple[Decimal | None, Decimal | None, bool]:
        """Legge «3,5 - 5,0», «< 5,0» e «> 60»."""
        operatore, soglia = self._numero(testo, decimale)
        if operatore:
            return (None, soglia, True) if operatore[0] == "<" else (soglia, None, True)
        estremi = re.split(r"\s*[-–]\s*", testo.strip())
        if len(estremi) == 2:
            (_, minimo), (_, massimo) = (self._numero(e, decimale) for e in estremi)
            if minimo is not None and massimo is not None:
                return minimo, massimo, True
        return None, None, False

"""Controlli S1-S7 sulle frasi della sintesi discorsiva (SR 4.1, RF-SIN-08).

I controlli sono lessicali: possono lasciar passare parafrasi scorrette sottili, per questo il
riferimento resta la sintesi strutturata."""

from __future__ import annotations

import re
from dataclasses import dataclass

from .analizzatore import Analizzatore
from .composizione import numero_it
from .gravita import posizione_nell_intervallo
from .lessico import Lessico, numeri, parole, parole_piene
from .tipi import EsitoConfronto, LivelloGravita


@dataclass
class DatoCitabile:
    """Un dato della sintesi come lo vede il servizio IA: identificativo breve e testo delle righe."""

    codice: str  # D1, D2, ...
    righe: list[str]  # righe della sintesi strutturata da cui proviene
    dato: object
    verificato: bool
    andamento: EsitoConfronto | None = None  # per i valori: rispetto alla misura precedente
    critico: bool = False
    follow_up: str | None = None  # il controllo consigliato, se la sintesi lo riporta
    importanti: tuple[str, ...] = ()  # le righe che il testo non può tralasciare

    @property
    def e_reperto(self) -> bool:
        return hasattr(self.dato, "polarita")


class ControlloDiscorsiva:
    def __init__(self, analizzatore: Analizzatore, lessico: Lessico, liste: dict, unita_laboratorio: list[str]):
        self._analizzatore, self._lessico = analizzatore, lessico
        self._gravita = [t.lower() for t in liste["termini_gravita"]]
        self._andamento = {EsitoConfronto(k.upper()): v for k, v in liste["andamento"].items()}
        self._direzione = liste["direzione"]
        self._vietati = [t.lower() for t in liste["termini_vietati"]]
        self._collegamento = set(liste["parole_di_collegamento"])
        lettere = "|".join(liste["numeri_in_lettere"])
        misure = "mm|cm|ml|millimetri|centimetri|giorni|settimane|mesi|anni|per cento"
        unita = "|".join(re.escape(u) for u in sorted(unita_laboratorio, key=len, reverse=True))
        self._quantita = re.compile(rf"(\d+(?:,\d+)?)\s*({unita})(?!\w)")
        self._in_lettere = re.compile(rf"(?<!\w)(?:{lettere})\s+(?:{misure})(?!\w)")

    @staticmethod
    def _contiene(testo: str, espressioni: list[str]) -> str | None:
        return next((e for e in espressioni if re.search(rf"(?<!\w){re.escape(e)}(?!\w)", testo)), None)

    def _valori_al_loro_posto(self, testo: str, citati: list[DatoCitabile]) -> bool:
        """Ogni valore segue il nome del proprio esame, e «alto» o «basso» corrispondono al dato.

        Serve quando una frase riunisce più valori: i numeri sarebbero tutti giusti anche se scambiati."""
        testo = testo.replace("-", " ")
        valori = [d.dato for d in citati if not d.e_reperto]
        nomi = {v.parametro.lower().replace("-", " ") for v in valori}
        if not nomi:
            return True
        schema = "|".join(re.escape(n) for n in sorted(nomi, key=len, reverse=True))
        posti = [(m[0], *m.span()) for m in re.finditer(rf"(?<!\w)(?:{schema})(?!\w)", testo)]
        confini = [0, *(m.start() for m in re.finditer(r";|(?<!\w)(?:ma|mentre|tuttavia)(?!\w)", testo)), len(testo)]
        for v in valori:
            for i, (nome, _, fine) in enumerate(posti):
                tratto = testo[fine : posti[i + 1][1] if i + 1 < len(posti) else len(testo)]
                if nome == v.parametro.lower().replace("-", " ") and numero_it(v.valore) in re.findall(
                    r"\d+(?:,\d+)?", tratto
                ):
                    break
            else:
                return False
            inizio = posti[i][1]
            proposizione = testo[max(c for c in confini if c <= inizio) : min(c for c in confini if c > inizio)]
            scritte = {k for k, parole in self._direzione.items() if self._contiene(proposizione, parole)}
            if scritte and scritte != {posizione_nell_intervallo(v)}:
                return False
        return True

    def controlla(self, testo: str, citati: list[DatoCitabile]) -> list[str]:
        """Restituisce i controlli falliti; una lista vuota significa frase accettata."""
        falliti, minuscolo = [], testo.lower()
        if not any(d.verificato for d in citati):
            falliti.append("S1")

        fonti = " | ".join(r for d in citati for r in d.righe)
        numeri = set(re.findall(r"\d+(?:[,/]\d+)*", testo))
        if (
            not numeri <= set(re.findall(r"\d+(?:[,/]\d+)*", fonti))
            or not set(self._quantita.findall(testo)) <= set(self._quantita.findall(fonti))
            or not self._lessico.misure(testo) <= self._lessico.misure(fonti)
            or not self._valori_al_loro_posto(minuscolo, citati)
            or self._in_lettere.search(minuscolo)  # «sedici mm» sfuggirebbe al confronto tra cifre
        ):
            falliti.append("S2")

        for d in (d for d in citati if d.e_reperto):
            letto = self._analizzatore.analizza(testo, d.dato.entita)
            if letto is None or (letto.polarita, letto.certezza) != (d.dato.polarita, d.dato.certezza):
                falliti.append("S3")
                break

        if not self._lessico.gruppi(testo) <= self._lessico.gruppi(fonti):
            falliti.append("S4")

        critico = any(r.livello == LivelloGravita.CRITICO for d in citati if not d.e_reperto for r in d.dato.regole)
        if self._contiene(minuscolo, self._gravita) and not critico:
            falliti.append("S5")

        noti = {d.dato.confronto if d.e_reperto else d.andamento for d in citati}
        for esito, espressioni in self._andamento.items():
            if self._contiene(minuscolo, espressioni) and esito not in noti:
                falliti.append("S6")
                break
        # S7: terapie, cause e giudizi rassicuranti non sono mai nelle righe, quindi il modello li ha aggiunti.
        ammessi = fonti.lower()
        if self._contiene(minuscolo, [t for t in self._vietati if not self._contiene(ammessi, [t])]):
            falliti.append("S7")
        return falliti

    def parole_nuove(self, testo: str, righe: list[str]) -> list[str]:
        """Parole di una frase accettata che non vengono dai suoi dati né servono solo a collegarli.

        Non bastano a scartare la frase, ma il medico le vede sottolineate."""
        fonti = {p[:5] for r in righe for p in parole(r)}
        return [
            p
            for p in dict.fromkeys(parole(testo))
            if len(p) > 3 and not p[0].isdigit() and p not in self._collegamento and p[:5] not in fonti
        ]


def dati_omessi(citabili: list[DatoCitabile], accettate: list[tuple[str, list[DatoCitabile]]]) -> list[DatoCitabile]:
    """Valori critici e controlli consigliati che nessuna frase accettata riporta davvero.

    Citare il codice non basta: il testo deve contenere il valore, o i numeri e le parole del controllo."""

    def riportato(d: DatoCitabile) -> bool:
        testi = [testo for testo, citati in accettate if d in citati]
        if d.critico and not any(numero_it(d.dato.valore) in testo for testo in testi):
            return False
        if d.follow_up:
            attese = parole_piene(d.follow_up)
            return any(
                numeri(d.follow_up) <= numeri(testo) and len(attese & set(parole(testo))) * 2 >= len(attese)
                for testo in testi
            )
        return True

    return [d for d in citabili if (d.critico or d.follow_up) and not riportato(d)]

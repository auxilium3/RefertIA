"""Copertura delle frasi: misura che cosa non è stato estratto (DP 6.8, RF-COP-01, RF-COP-02)."""

from __future__ import annotations

import re

from .lessico import LATI, Lessico, parole
from .tipi import MotivoNonClinica, Sezione, StatoCopertura


class CalcoloCopertura:
    def __init__(self, lessico: Lessico, raccomandazioni: list[str], espressioni_non_cliniche: list[str]):
        self._lessico = lessico
        self._raccomandazioni = [re.compile(rf"(?<!\w){re.escape(e)}(?!\w)") for e in raccomandazioni]
        self._non_cliniche = [re.compile(rf"(?<!\w){re.escape(e)}(?!\w)") for e in espressioni_non_cliniche]

    def stato(
        self, testo: str, sezione: Sezione | None, reperti: list, motivo: MotivoNonClinica | None
    ) -> tuple[StatoCopertura, str | None]:
        """reperti: quelli che citano la frase e hanno superato V1 e V2 (o inseriti dal medico).
        Restituisce lo stato e, se la frase è parziale, che cosa manca."""
        termini, misure = self._lessico.gruppi(testo), self._lessico.misure(testo)
        if not reperti:
            # Fuori dalla sezione Tecnica non basta la parola del servizio IA: «Quadro stazionario» o una
            # malattia che il lessico non conosce sparirebbero senza avviso.
            riconosciuta = sezione == Sezione.TECNICA or any(e.search(testo.lower()) for e in self._non_cliniche)
            ammessa = motivo is not None and sezione != Sezione.CONCLUSIONI and riconosciuta
            ammessa = ammessa and not termini and not misure
            return (StatoCopertura.NON_CLINICA if ammessa else StatoCopertura.NON_COPERTA), None
        dati = " | ".join(p for r in reperti for p in (r.entita, r.sede, r.follow_up) if p)
        mancanti = sorted(termini - self._lessico.gruppi(dati)) + sorted(misure - self._lessico.misure(dati))
        mancanti += sorted({LATI[p] for p in parole(testo) if p in LATI} - {LATI[p] for p in parole(dati) if p in LATI})
        if any(e.search(testo.lower()) for e in self._raccomandazioni) and not any(r.follow_up for r in reperti):
            mancanti.append("follow-up raccomandato")
        if mancanti:
            return StatoCopertura.PARZIALE, "non estratto: " + ", ".join(m.replace("_", " ") for m in mancanti)
        return StatoCopertura.COPERTA, None

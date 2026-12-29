"""Dizionario dei parametri di laboratorio: codici LOINC, unità ammesse, plausibilità."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Parametro:
    loinc: str
    nome: str
    unita_ammesse: dict[str, tuple[Decimal, Decimal]]


class Dizionario:
    def __init__(self, parametri: list[dict], grafie_unita: dict[str, list[str]]):
        self.per_loinc: dict[str, Parametro] = {}
        self._per_nome: dict[str, Parametro] = {}
        for p in parametri:
            limiti = {u: (Decimal(str(lo)), Decimal(str(hi))) for u, (lo, hi) in p["unita_ammesse"].items()}
            parametro = Parametro(p["loinc"], p["nome"], limiti)
            self.per_loinc[parametro.loinc] = parametro
            for nome in (p["nome"], *p["sinonimi"]):
                self._per_nome[self._chiave(nome)] = parametro
        self._unita = {g: u for u, grafie in grafie_unita.items() for g in (u, *grafie)}

    @staticmethod
    def _chiave(nome: str) -> str:
        return " ".join(nome.lower().split())

    def trova(self, nome: str) -> Parametro | None:
        return self._per_nome.get(self._chiave(nome))

    def normalizza_unita(self, unita: str) -> str:
        """Riporta le grafie diverse della stessa unità a quella usata nel sistema.
        Non converte mai un'unità in un'altra (RF-GRA-04)."""
        unita = unita.strip()
        return self._unita.get(unita, unita)

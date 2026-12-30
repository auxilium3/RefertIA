"""Carica i file versionati di config/ e costruisce gli oggetti del dominio (RNF-MAN-02)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml

from .dominio.analizzatore import Analizzatore
from .dominio.confronti import EsamiDiConfronto
from .dominio.copertura import CalcoloCopertura
from .dominio.discorsiva import ControlloDiscorsiva
from .dominio.dizionario import Dizionario
from .dominio.laboratorio import ParserLaboratorio
from .dominio.lessico import Lessico
from .dominio.lettura import LettoreTesto
from .impostazioni import impostazioni


@dataclass(frozen=True)
class Configurazione:
    dizionario: Dizionario
    intervalli: dict[str, dict[str, list]]
    parser: ParserLaboratorio
    lettore: LettoreTesto
    lessico: Lessico
    analizzatore: Analizzatore
    copertura: CalcoloCopertura
    confronti: EsamiDiConfronto
    discorsiva: ControlloDiscorsiva
    regole: list[dict]


def _decimale(x) -> Decimal | None:
    return None if x is None else Decimal(str(x))


def carica(cartella: Path) -> Configurazione:
    def leggi(nome: str):
        return yaml.safe_load((cartella / nome).read_text("utf-8"))

    parametri, contesto, testo, lessico_it = (
        leggi(n) for n in ("parametri.yaml", "contesto/it.yaml", "testo/it.yaml", "lessico/it.yaml")
    )
    dizionario = Dizionario(parametri["parametri"], parametri["grafie_unita"])
    lessico = Lessico(lessico_it["reperti"] | lessico_it["organi"], testo["unita_nel_testo"])
    analizzatore = Analizzatore(contesto)
    modelli = [yaml.safe_load(f.read_text("utf-8")) for f in sorted((cartella / "modelli-lettura").glob("*.yaml"))]
    intervalli = {
        lab["nome"]: {
            loinc: [[_decimale(a), _decimale(b)] for a, b in lista] for loinc, lista in lab["intervalli"].items()
        }
        for lab in leggi("laboratori.yaml")["laboratori"]
    }
    return Configurazione(
        dizionario=dizionario,
        intervalli=intervalli,
        parser=ParserLaboratorio(modelli, dizionario),
        lettore=LettoreTesto(testo),
        lessico=lessico,
        analizzatore=analizzatore,
        copertura=CalcoloCopertura(
            lessico, [r["espressione"] for r in contesto["raccomandazione"]], contesto["non_cliniche"]
        ),
        confronti=EsamiDiConfronto(testo["modalita"]),
        discorsiva=ControlloDiscorsiva(analizzatore, lessico, contesto, list(parametri["grafie_unita"])),
        regole=leggi("regole/laboratorio.yaml"),
    )


@lru_cache
def configurazione() -> Configurazione:
    return carica(impostazioni().cartella_config)

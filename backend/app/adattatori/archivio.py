"""Archivio dei file originali: si scrive una volta sola e poi si legge soltanto (RNF-SEC-05)."""

from __future__ import annotations

import hashlib
import os
import uuid
from pathlib import Path


def impronta(contenuto: bytes) -> str:
    return hashlib.sha256(contenuto).hexdigest()


class Archivio:
    def __init__(self, cartella: Path):
        self._cartella = cartella

    def salva(self, contenuto: bytes, estensione: str) -> tuple[str, str]:
        """Salva il file e restituisce percorso relativo e impronta SHA-256 (RF-IMP-03)."""
        nome = uuid.uuid4().hex
        relativo = Path(nome[:2]) / f"{nome}{estensione}"
        percorso = self._cartella / relativo
        percorso.parent.mkdir(parents=True, exist_ok=True)
        with open(percorso, "xb") as f:  # «x»: fallisce se il file esiste già
            f.write(contenuto)
        os.chmod(percorso, 0o444)
        return relativo.as_posix(), impronta(contenuto)

    def leggi(self, relativo: str, sha256: str) -> bytes | None:
        """Contenuto dell'originale, oppure None se manca o se l'impronta è cambiata (RF-IMP-04)."""
        try:
            contenuto = (self._cartella / relativo).read_bytes()
        except OSError:
            return None
        return contenuto if impronta(contenuto) == sha256 else None

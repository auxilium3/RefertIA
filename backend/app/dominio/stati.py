"""Ciclo di vita della sintesi con il pattern State (SR 2.2, UML Tabella 5.2).

Ogni classe ridefinisce solo le transizioni ammesse dal suo stato; le altre sono rifiutate."""

from __future__ import annotations

from .tipi import StatoSintesi as S


class TransizioneNonAmmessa(Exception):
    pass


class Stato:
    nome: S

    def _rifiuta(self, operazione: str) -> S:
        raise TransizioneNonAmmessa(
            f"non si può {operazione} una sintesi nello stato {self.nome.value.replace('_', ' ').lower()}"
        )

    def completa(self, elaborabile: bool) -> S:
        return self._rifiuta("completare")

    def apri_coda(self) -> S:
        return self._rifiuta("aprire la coda di")

    def conferma(self, senza_decisione: int) -> S:
        return self._rifiuta("confermare")

    def scarta(self) -> S:
        return self._rifiuta("scartare")

    def rendi_obsoleta(self) -> S:
        return S.OBSOLETA


class InElaborazione(Stato):
    nome = S.IN_ELABORAZIONE

    def completa(self, elaborabile):
        return S.DA_VERIFICARE if elaborabile else S.ERRORE_ELABORAZIONE


class DaVerificare(Stato):
    nome = S.DA_VERIFICARE

    def apri_coda(self):
        return S.IN_VERIFICA

    def scarta(self):
        return S.SCARTATA


class InVerifica(Stato):
    nome = S.IN_VERIFICA

    def apri_coda(self):
        return S.IN_VERIFICA

    def conferma(self, senza_decisione):
        if senza_decisione:
            raise TransizioneNonAmmessa(f"{senza_decisione} elementi della coda sono senza decisione")
        return S.VERIFICATA

    def scarta(self):
        return S.SCARTATA


class Verificata(Stato):
    nome = S.VERIFICATA


class ErroreElaborazione(Stato):
    nome = S.ERRORE_ELABORAZIONE


class Scartata(Stato):
    """Stato finale: resta la traccia dello scarto e del suo motivo."""

    nome = S.SCARTATA

    def rendi_obsoleta(self):
        return S.SCARTATA


class Obsoleta(Stato):
    nome = S.OBSOLETA


_STATI = {
    c.nome: c() for c in (InElaborazione, DaVerificare, InVerifica, Verificata, ErroreElaborazione, Scartata, Obsoleta)
}


def stato_di(nome: S) -> Stato:
    return _STATI[S(nome)]

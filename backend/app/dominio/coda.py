"""Costruzione della coda di revisione (SR 4.1, RF-REV-01, RF-REV-02).

La coda contiene tutti e soli gli elementi elencati nella SR, in sette classi di priorità. Un dato che
rientra in più classi compare una volta sola, nella classe più urgente e con tutti i motivi, perché la
decisione del medico riguarda il dato."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from .tipi import (
    Certezza,
    EsitoConfronto,
    EsitoVerifica,
    LivelloGravita,
    Sezione,
    StatoCopertura,
    StatoDato,
    StatoReferto,
)

_STATI_DA_SEGNALARE = {
    StatoReferto.NON_INTERPRETATO: "referto non interpretato",
    StatoReferto.ERRORE: "errore di elaborazione del referto",
    StatoReferto.ALTERATO: "referto alterato rispetto all'originale importato",
}


@dataclass
class ElementoCoda:
    motivi: list[tuple[int, str]] = field(default_factory=list)
    dato: object = None
    frase: object = None
    referto: object = None

    @property
    def priorita(self) -> int:
        return min(classe for classe, _ in self.motivi)

    @property
    def motivo(self) -> str:
        return "; ".join(testo for _, testo in sorted(self.motivi, key=lambda m: m[0]))


def _verifiche(dato) -> list[tuple[int, str]]:
    return [
        (2, f"{'discordanza' if v.esito == EsitoVerifica.DISCORDANZA else 'controllo fallito'} {v.tipo}: {v.dettaglio}")
        for v in dato.verifiche
        if v.esito != EsitoVerifica.SUPERATA
    ]


def motivi_valore(v, unita_diversa: bool) -> list[tuple[int, str]]:
    motivi = [
        (1, f"valore critico, regola {r.codice} v{r.versione}") for r in v.regole if r.livello == LivelloGravita.CRITICO
    ]
    motivi += _verifiche(v)
    if unita_diversa:
        motivi.append((2, f"unità «{v.unita}» diversa da quella della regola: il valore non è stato classificato"))
    return motivi


def motivi_reperto(r) -> list[tuple[int, str]]:
    motivi = _verifiche(r)
    if r.confronto in (EsitoConfronto.NUOVO, EsitoConfronto.AUMENTATO):
        motivi.append((4, f"confronto con esito «{r.confronto.lower()}»"))
    if r.certezza != Certezza.CERTO:
        motivi.append((5, f"reperto {r.certezza.lower()}"))
    if r.follow_up:
        motivi.append((6, "follow-up raccomandato"))
    return motivi


def costruisci_coda(
    valori: list, reperti: list, frasi: list, referti: list, unita_diverse: set, avvisi: dict | None = None
) -> list[ElementoCoda]:
    """unita_diverse: identificativi dei valori con unità diversa da quella della regola.
    avvisi: per identificativo del referto, che cosa controllare sul referto intero (RF-IMP-07)."""
    elementi = [
        ElementoCoda(motivi_valore(v, v.id in unita_diverse), dato=v) for v in valori if v.stato != StatoDato.SOSTITUITO
    ]
    elementi += [ElementoCoda(motivi_reperto(r), dato=r) for r in reperti if r.stato != StatoDato.SOSTITUITO]
    for f in frasi:
        if f.copertura in (StatoCopertura.PARZIALE, StatoCopertura.NON_COPERTA):
            stato = "coperta solo in parte" if f.copertura == StatoCopertura.PARZIALE else "non coperta"
            dove, classe = (" delle Conclusioni", 3) if f.sezione == Sezione.CONCLUSIONI else ("", 7)
            dettaglio = f" ({f.dettaglio_copertura})" if f.dettaglio_copertura else ""
            elementi.append(ElementoCoda([(classe, f"frase{dove} {stato}{dettaglio}")], frase=f))
    for r in referti:
        if r.stato in _STATI_DA_SEGNALARE:
            elementi.append(
                ElementoCoda(
                    [(2, _STATI_DA_SEGNALARE[r.stato] + (f": {r.dettaglio_stato}" if r.dettaglio_stato else ""))],
                    referto=r,
                )
            )
        else:  # righe di laboratorio non lette (RF-LAB-02) e dubbi sull'identità o sui doppioni (RF-IMP-07)
            da_dire = [r.dettaglio_stato, *(avvisi or {}).get(r.id, [])]
            elementi.append(ElementoCoda([(2, testo) for testo in da_dire if testo], referto=r))

    def ordine(e: ElementoCoda):
        origine = e.referto or (e.frase or e.dato).referto
        posizione = getattr(e.dato or e.frase, "riga", None) or getattr(
            e.frase or getattr(e.dato, "frase", None), "numero", 0
        )
        return e.priorita, -(origine.data_esame or date.min).toordinal(), str(origine.id), posizione

    return sorted((e for e in elementi if e.motivi), key=ordine)

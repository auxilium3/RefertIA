"""Quanti errori del servizio IA vengono segnalati dai controlli automatici, sul set annotato.

Uso:  python strumenti/valuta_controlli.py
      docker compose exec backend python /app/strumenti/valuta_controlli.py

Parte dalle annotazioni corrette e, un reperto alla volta, inserisce un errore di ogni tipo. L'errore è
«segnalato» se una verifica V1-V3 non è superata o se la copertura della frase peggiora: in entrambi i
casi il dato o la frase entra in coda. Misura anche i falsi allarmi sulle annotazioni senza errori.
Liste di espressioni e frasi sono state scritte insieme: le percentuali valgono per questo set.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from collections.abc import Iterator
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

RADICE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RADICE / "backend"))
os.environ.setdefault("JWT_SEGRETO", "non-usato-dagli-strumenti-da-riga-di-comando")

from app.adattatori.servizio_ia import posizione_citazione  # noqa: E402
from app.configurazione import Configurazione, carica  # noqa: E402
from app.dominio import verifiche  # noqa: E402
from app.dominio.lessico import parole_piene  # noqa: E402
from app.dominio.tipi import (  # noqa: E402
    Certezza,
    EsitoConfronto,
    EsitoVerifica,
    FraseReferto,
    MotivoNonClinica,
    Polarita,
    Sezione,
    StatoCopertura,
)

GRAVITA_COPERTURA = [StatoCopertura.NON_CLINICA, StatoCopertura.COPERTA, StatoCopertura.PARZIALE, StatoCopertura.NON_COPERTA]
LATI = {"destro": "sinistro", "destra": "sinistra", "dx": "sx", "sinistro": "destro", "sinistra": "destra", "sx": "dx"}


def frasi_annotate(cartella: Path = RADICE / "dati-test" / "annotazioni") -> list[tuple[str, dict]]:
    """(paziente/file, frase annotata) per tutti i referti di imaging."""
    trovate = []
    for f in sorted(cartella.glob("*/*.json")):
        a = json.loads(f.read_text("utf-8"))
        if a["tipo"] == "IMAGING":
            trovate += [(f"{f.parent.name}/{a['file']}", frase) for frase in a["frasi"]]
    return trovate


def controlla(frase: dict, reperti: list[dict], motivo: str | None, conf: Configurazione) -> tuple[set[str], StatoCopertura]:
    """Verifiche non superate, per esempio {"V3"}, e copertura della frase con questi reperti."""
    testo, sezione = frase["testo"], frase["sezione"] and Sezione(frase["sezione"])
    f = FraseReferto(frase["numero"], 0, len(testo), sezione, testo)
    segnalate, validi = set(), []
    for r in reperti:
        inizio, fine = posizione_citazione(r["citazione"], testo)
        dato = SimpleNamespace(**r | {
            "inizio": inizio, "fine": fine, "polarita": Polarita(r["polarita"]), "certezza": Certezza(r["certezza"]),
            "confronto": r["confronto"] and EsitoConfronto(r["confronto"]),
            "data_confronto": r["data_confronto"] and date.fromisoformat(r["data_confronto"]),
        })
        v1 = verifiche.verifica_esistenza(dato, testo, f)
        v2 = verifiche.verifica_attribuzione(dato, f, conf.lessico)
        v3, _ = verifiche.verifica_interpretazione(dato, f, conf.analizzatore)
        segnalate |= {v.tipo.value for v in (v1, v2, v3) if v and v.esito != EsitoVerifica.SUPERATA}
        if v1.esito == v2.esito == EsitoVerifica.SUPERATA:
            validi.append(dato)
    return segnalate, conf.copertura.stato(testo, sezione, validi, motivo and MotivoNonClinica(motivo))[0]


def errori_possibili(r: dict, frase: dict, altre: list[dict]) -> Iterator[tuple[str, dict | None]]:
    """(tipo di errore, reperto sbagliato). None: il reperto non viene restituito."""
    yield "negazione invertita", r | {"polarita": "ASSENTE" if r["polarita"] == "PRESENTE" else "PRESENTE"}
    if r["certezza"] == "CERTO":
        yield "incertezza aggiunta", r | {"certezza": "POSSIBILE"}
    else:
        yield "incertezza persa", r | {"certezza": "CERTO"}
    if r["confronto"]:
        yield "confronto perso", r | {"confronto": None, "data_confronto": None}
    else:
        yield "confronto inventato", r | {"confronto": "NUOVO"}
    if r["sede"]:
        yield "sede omessa", r | {"sede": None}
        lato = re.sub(r"\b(" + "|".join(LATI) + r")\b", lambda m: LATI[m[0]], r["sede"])
        if lato != r["sede"]:
            yield "lato scambiato nella sede", r | {"sede": lato}
    altra = next((x for x in altre if x["sede"] and not parole_piene(x["sede"]) <= parole_piene(frase["testo"])), None)
    if altra:
        yield "sede di un'altra frase", r | {"sede": altra["sede"]}
    estraneo = next((x for x in altre if not parole_piene(x["entita"]) & parole_piene(frase["testo"])), None)
    if estraneo:
        yield "reperto di un'altra frase", r | {"entita": estraneo["entita"]}
    misura = re.sub(r"\d+(?:,\d+)?", lambda m: str(int(float(m[0].replace(",", ".")) * 2)), r["entita"])
    if misura != r["entita"]:
        yield "misura sbagliata", r | {"entita": misura}
    if "maligno" not in frase["testo"].lower():
        yield "aggettivo aggiunto al reperto", r | {"entita": f"{r['entita']} maligno"}
    if not r["follow_up"]:
        yield "controllo consigliato inventato", r | {"follow_up": "controllo a 3 mesi"}
    yield "citazione inventata", r | {"citazione": "Reperto non descritto in questa frase"}
    yield "reperto omesso", None
    if r["follow_up"]:
        yield "follow-up omesso", r | {"follow_up": None}
        numero = re.sub(r"\d+", lambda m: str(int(m[0]) * 2), r["follow_up"])
        if numero != r["follow_up"]:
            yield "intervallo del follow-up sbagliato", r | {"follow_up": numero}
    if r["data_confronto"]:
        giorno_dopo = date.fromisoformat(r["data_confronto"]) + timedelta(days=1)
        yield "data del confronto sbagliata", r | {"data_confronto": giorno_dopo.isoformat()}


def main() -> None:
    conf = carica(RADICE / "config")
    frasi = frasi_annotate()
    inseriti, segnalati, da_verifiche, sfuggiti = Counter(), Counter(), Counter(), []
    reperti = falsi_dato = falsi_frase = 0
    for nome, f in frasi:
        base, copertura_base = controlla(f, f["reperti"], f["motivo"], conf)
        reperti += len(f["reperti"])
        falsi_dato += sum(bool(controlla(f, [r], None, conf)[0]) for r in f["reperti"])
        falsi_frase += copertura_base.value != f["copertura"]
        altre = [r for n, x in frasi if n == nome and x is not f for r in x["reperti"]]
        for i, r in enumerate(f["reperti"]):
            for tipo, sbagliato in errori_possibili(r, f, altre):
                nuovi = [*f["reperti"][:i], *([sbagliato] if sbagliato else []), *f["reperti"][i + 1 :]]
                verificate, copertura = controlla(f, nuovi, f["motivo"], conf)
                peggiora = GRAVITA_COPERTURA.index(copertura) > max(1, GRAVITA_COPERTURA.index(copertura_base))
                inseriti[tipo] += 1
                da_verifiche[tipo] += bool(verificate - base)
                if verificate - base or peggiora:
                    segnalati[tipo] += 1
                else:
                    sfuggiti.append((tipo, nome, f["testo"], r["entita"]))

    print(f"Set annotato: {len({n for n, _ in frasi})} referti di imaging, {len(frasi)} frasi, {reperti} reperti\n")
    print(f"{'Tipo di errore':<38}{'Inseriti':>9}{'V1-V3':>8}{'Totale':>8}{'Quota':>9}")
    for tipo in inseriti:
        quota = f"{100 * segnalati[tipo] / inseriti[tipo]:.1f}%".replace(".", ",")
        print(f"{tipo:<38}{inseriti[tipo]:>9}{da_verifiche[tipo]:>8}{segnalati[tipo]:>8}{quota:>9}")
    n, si = sum(inseriti.values()), sum(segnalati.values())
    print(f"{'Tutti':<38}{n:>9}{sum(da_verifiche.values()):>8}{si:>8}{f'{100 * si / n:.1f}%'.replace('.', ','):>9}")
    print(f"\nFalsi allarmi senza errori: {falsi_dato} reperti su {reperti}, {falsi_frase} frasi su {len(frasi)}")
    if "--sfuggiti" in sys.argv:
        print("\nErrori non segnalati:")
        for tipo, nome, testo, entita in sfuggiti:
            print(f"- {tipo} | {nome} | {entita} | {testo}")
    else:
        print("Con --sfuggiti si vede l'elenco degli errori non segnalati.")
    # Le annotazioni corrette devono passare tutti i controlli: altrimenti qualcosa si è rotto.
    sys.exit(1 if falsi_dato or falsi_frase else 0)


if __name__ == "__main__":
    main()

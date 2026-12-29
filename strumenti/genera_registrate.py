"""Costruisce le risposte registrate di servizio-ia/registrate a partire dalle annotazioni.

Uso:  python strumenti/genera_registrate.py

Queste risposte NON sono state prodotte da un modello: riportano le annotazioni di riferimento, con gli
errori elencati in dati-test/errori-inseriti.yaml. Servono ai test, alla demo e allo studio con utenti.
Le prestazioni di un modello vero si misurano con strumenti/valuta_modello.py.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
from datetime import date
from pathlib import Path

import yaml

RADICE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RADICE / "backend"), str(RADICE / "strumenti")]
os.environ.setdefault("JWT_SEGRETO", "non-usato-dagli-strumenti-da-riga-di-comando")

import genera_dati  # noqa: E402

from app.adattatori.servizio_ia import AdattatoreRegistrato, Estrazione, ServizioIA  # noqa: E402
from app.dominio.pseudonimi import pseudonimizza  # noqa: E402

DESTINAZIONE = RADICE / "servizio-ia" / "registrate"


def risposta(frasi: list[dict], errori: list[dict]) -> dict:
    reperti = []
    for f in frasi:
        for r in f["reperti"]:
            voce = {"frase": f["numero"], "citazione": r["citazione"]}
            voce |= {k: r[k] for k in ("entita", "sede", "polarita", "certezza", "confronto", "data_confronto", "follow_up")}
            errore = next((e for e in errori if (e["frase"], e["entita"]) == (f["numero"], r["entita"])), None)
            if errore:
                errori.remove(errore)
                if errore.get("ometti"):
                    continue
                voce |= errore["modifica"]
            reperti.append(voce)
    assert not errori, f"errori inseriti che non corrispondono a un reperto: {errori}"
    non_cliniche = [{"frase": f["numero"], "motivo": f["motivo"]} for f in frasi if f["motivo"]]
    return Estrazione(reperti=reperti, frasi_non_cliniche=non_cliniche).model_dump(mode="json")


def annotazioni() -> list[tuple[str, list[dict]]]:
    """(paziente/file, frasi annotate) per tutti i referti di imaging, compresi quelli per i tempi."""
    tutte = []
    for f in sorted((RADICE / "dati-test" / "annotazioni").glob("*/*.json")):
        a = json.loads(f.read_text("utf-8"))
        if a["tipo"] == "IMAGING":
            tutte.append((f"{f.parent.name}/{a['file']}", a["frasi"]))
    dizionario = {p["nome"]: p for p in yaml.safe_load((genera_dati.CONFIG / "parametri.yaml").read_text("utf-8"))["parametri"]}
    laboratori = {x["nome"]: x["intervalli"]
                  for x in yaml.safe_load((genera_dati.CONFIG / "laboratori.yaml").read_text("utf-8"))["laboratori"]}
    sorgenti = [yaml.safe_load(f.read_text("utf-8")) for f in sorted(genera_dati.SORGENTI.glob("*.yaml"))]
    prestazioni = genera_dati.paziente_prestazioni(sorgenti, laboratori, dizionario)
    tutte += [(f"{prestazioni['id']}/{r['file']}", genera_dati.annota_imaging(r)["frasi"]) for r in prestazioni["imaging"]]
    return tutte


def main() -> None:
    pazienti = {p["id"]: p for p in json.loads((RADICE / "dati-test" / "pazienti.json").read_text("utf-8"))}
    errori = yaml.safe_load((RADICE / "dati-test" / "errori-inseriti.yaml").read_text("utf-8"))
    shutil.rmtree(DESTINAZIONE, ignore_errors=True)
    DESTINAZIONE.mkdir(parents=True)
    for nome, frasi in annotazioni():
        paziente, file = nome.split("/")
        p = pazienti[paziente]
        dati = (p["nome"], p["cognome"], p["codice_fiscale"], date.fromisoformat(p["data_nascita"]))
        richiesta = ServizioIA.prepara_testo([(f["numero"], f["sezione"], pseudonimizza(f["testo"], *dati)) for f in frasi])
        contenuto = {"referto": nome, "richiesta_sha256": AdattatoreRegistrato.impronta(richiesta),
                     "risposta": risposta(frasi, errori.pop(nome, []))}
        (DESTINAZIONE / f"{paziente}_{Path(file).stem}.json").write_text(
            json.dumps(contenuto, ensure_ascii=False, indent=1) + "\n", "utf-8")
    assert not errori, f"referti inesistenti in errori-inseriti.yaml: {list(errori)}"
    print(f"{len(list(DESTINAZIONE.glob('*.json')))} risposte registrate")


if __name__ == "__main__":
    main()

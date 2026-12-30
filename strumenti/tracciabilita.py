"""Scrive docs/tracciabilita.md: per ogni requisito, i test automatici o l'ispezione che lo verificano.

Uso:  python strumenti/tracciabilita.py

I test del backend dichiarano i requisiti con @pytest.mark.requisito(...); quelli dell'interfaccia li
riportano tra parentesi nel nome. Termina con errore se un requisito non è collegato a nulla.
"""
from __future__ import annotations

import ast
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent
CODICE = re.compile(r"RN?F-[A-Z]{3}-\d\d")

# Verifiche che non sono un test automatico del repository.
ALTRE = {
    "RNF-PRE-01": "misura del 29/12/2026 con Groq, piano gratuito: non soddisfatto, mediana 157,5 s e massimo 204,4 s su 5 elaborazioni, senza referti in errore (`docs/misure/`)",
    "RNF-PRE-02": "misura del 29/12/2026 sul computer di riferimento, superata: massimo 478 ms (`docs/misure/`)",
    "RNF-USA-01": "non svolta: studio con almeno 6 partecipanti e questionario SUS",
    "RNF-PRI-01": "ispezione di `dati-test/`: ogni referto è generato da `strumenti/genera_dati.py`",
    "RNF-FLE-01": "job «sistema» dell'integrazione continua: `docker compose up` su una macchina pulita",
    "RNF-FLE-02": "job «sistema» dell'integrazione continua: prove su Chrome, Firefox ed Edge",
}
VERIFICHE = {"T": "test", "I": "ispezione", "A": "analisi", "D": "dimostrazione"}


def test_backend() -> dict[str, list[str]]:
    trovati = defaultdict(list)
    for f in sorted((RADICE / "backend" / "test").glob("*/test_*.py")):
        for nodo in ast.walk(ast.parse(f.read_text("utf-8"))):
            if isinstance(nodo, ast.FunctionDef):
                for d in nodo.decorator_list:
                    if isinstance(d, ast.Call) and ast.unparse(d.func) == "pytest.mark.requisito":
                        for a in d.args:
                            trovati[a.value].append(f"`{f.parent.name}/{f.name}::{nodo.name}`")
    return trovati


def test_frontend() -> dict[str, list[str]]:
    trovati = defaultdict(list)
    file = [*(RADICE / "frontend" / "src").rglob("*.test.ts*"), *(RADICE / "frontend" / "prove").glob("*.spec.ts")]
    for f in sorted(file):
        for _, titolo in re.findall(r'\b(?:it|test)\((["\'])(.+?)\1,', f.read_text("utf-8")):
            for codice in CODICE.findall(titolo):
                trovati[codice].append(f"`{f.name}`: {re.sub(r' *[(]RN?F-.*[)]$', '', titolo)}")
    return trovati


def main() -> None:
    backend, frontend = test_backend(), test_frontend()
    with (RADICE / "docs" / "requisiti.csv").open(encoding="utf-8", newline="") as f:
        requisiti = list(csv.DictReader(f, delimiter=";"))
    righe, scoperti = [], []
    for r in requisiti:
        codice = r["codice"]
        prove = [*dict.fromkeys(backend[codice]), *dict.fromkeys(frontend[codice]), *([ALTRE[codice]] if codice in ALTRE else [])]
        if not prove:
            scoperti.append(codice)
        righe.append(f"| {codice} | {r['titolo']} | {r['priorita']} | {VERIFICHE[r['verifica']]} | {'<br>'.join(prove) or '**nessuna**'} |")
    ignoti = {*backend, *frontend} - {r["codice"] for r in requisiti}
    testo = [
        "# Tracciabilità dei requisiti", "",
        "Generato da `strumenti/tracciabilita.py`: non modificare a mano. Codici, priorità e metodo di verifica",
        "vengono dalla specifica dei requisiti (SR); quelli segnati «aggiunto dopo la SR» sono spiegati in docs/decisioni.md (M9, M10, M12-M16, M18, M19).", "",
        "| Codice | Requisito | Pr. | Verifica (SR) | Dove si verifica |", "|---|---|---|---|---|", *righe, "",
    ]
    (RADICE / "docs" / "tracciabilita.md").write_text("\n".join(testo), "utf-8", newline="\n")
    print(f"{len(requisiti)} requisiti, {len(requisiti) - len(scoperti)} collegati a una verifica")
    if scoperti or ignoti:
        sys.exit(f"senza verifica: {scoperti}; codici inesistenti: {sorted(ignoti)}")


if __name__ == "__main__":
    main()

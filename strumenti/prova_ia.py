"""Prova veloce del servizio IA configurato nel file .env: due richieste con dati inventati.

Uso, con il sistema avviato:  docker compose exec backend python /app/strumenti/prova_ia.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

RADICE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RADICE / "backend"))

from app.adattatori.servizio_ia import RispostaNonValida, ServizioNonDisponibile, servizio_ia  # noqa: E402
from app.impostazioni import impostazioni  # noqa: E402

REFERTO = [
    (1, "TECNICA", "Esame eseguito senza mezzo di contrasto."),
    (2, "REPERTI", "Nodulo di 7 mm al lobo superiore destro."),
    (3, "REPERTI", "Non versamento pleurico."),
    (4, "CONCLUSIONI", "Nodulo polmonare destro, si consiglia controllo TC a 6 mesi."),
]
RIGHE = """[D1] Critico: potassio 2,6 mmol/L (15/10/2026)
[D2] Presente: Nodulo di 7 mm, lobo superiore destro (TC torace, 12/10/2026)
[D3] Assente: versamento pleurico (TC torace, 12/10/2026)"""


def main() -> int:
    if impostazioni().ia_adattatore == "registrato":
        print("Nel file .env c'è IA_ADATTATORE=registrato: nessun modello da provare.")
        return 1
    ia = servizio_ia()
    print(f"Modello: {ia.nome_modello}\n")
    try:
        inizio = time.monotonic()
        estrazione, _ = ia.estrai_reperti(ia.prepara_testo(REFERTO))
        print(f"1. Lettura di un referto: riuscita in {time.monotonic() - inizio:.1f} s")
        for r in estrazione.reperti:
            print(f"   frase {r.frase}: {r.entita} | {r.polarita}, {r.certezza} | controllo: {r.follow_up or 'nessuno'}")
        inizio = time.monotonic()
        testo, _ = ia.scrivi_sintesi(RIGHE)
        print(f"\n2. Sintesi discorsiva: riuscita in {time.monotonic() - inizio:.1f} s")
        for f in testo.frasi:
            print(f"   {f.testo} [{', '.join(f.dati)}]")
    except ServizioNonDisponibile as e:
        print(f"NON FUNZIONA: {e}.")
        return 1
    except RispostaNonValida as e:
        print(f"Il modello risponde, ma fuori dallo schema ({e}). Riprovare una volta.")
        return 1
    print("\nTutto funziona.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

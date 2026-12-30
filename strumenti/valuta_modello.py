"""Accuratezza del modello configurato (IA_ADATTATORE, IA_MODELLO) sul set annotato, ed effetto dei controlli.

Uso, con il sistema avviato e IA_ADATTATORE=groq, api oppure locale nel file .env:
      docker compose exec backend python /app/strumenti/valuta_modello.py
      docker compose exec backend python /app/strumenti/valuta_modello.py paziente-06

Legge ogni referto di imaging annotato come fa il sistema (pseudonimizzato, frase per frase) e confronta i
reperti con le annotazioni. Con l'adattatore «registrato» il risultato non dice nulla sul modello: le
risposte registrate sono state costruite dalle annotazioni.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from datetime import date

from valuta_controlli import GRAVITA_COPERTURA, RADICE, controlla, frasi_annotate

from app.adattatori.servizio_ia import RispostaNonValida, ServizioNonDisponibile, servizio_ia
from app.configurazione import carica
from app.dominio.lessico import parole_piene
from app.dominio.pseudonimi import pseudonimizza
from app.dominio.tipi import StatoCopertura
from app.impostazioni import impostazioni

ATTRIBUTI = ("polarita", "certezza", "confronto", "data_confronto")


def somiglianza(a: str, b: str) -> float:
    """Parole in comune tra due entità, da 0 a 1."""
    x, y = parole_piene(a), parole_piene(b)
    return len(x & y) / len(x | y) if x | y else 0.0


def abbina(attesi: list[dict], trovati: list[dict]) -> list[tuple[dict, dict]]:
    """Coppie (annotato, restituito) dentro una frase, dalla più somigliante. Serve almeno una parola in comune."""
    candidate = sorted(((somiglianza(a["entita"], t["entita"]), i, j) for i, a in enumerate(attesi) for j, t in enumerate(trovati)),
                       key=lambda c: (-c[0], c[1], c[2]))
    coppie, usati_a, usati_t = [], set(), set()
    for valore, i, j in candidate:
        if valore > 0 and i not in usati_a and j not in usati_t:
            coppie.append((attesi[i], trovati[j]))
            usati_a.add(i)
            usati_t.add(j)
    return coppie


def quota(parte: int, totale: int) -> str:
    return f"{parte}/{totale}" + (f" ({100 * parte / totale:.1f}%)".replace(".", ",") if totale else "")


def interroga(ia, testo: str, nome: str, c: Counter):
    """Come nel sistema: una sola ripetizione se la risposta non rispetta lo schema."""
    for tentativo in (1, 2):
        try:
            return ia.estrai_reperti(testo)[0]
        except RispostaNonValida as e:
            c["risposte non valide"] += 1
            if tentativo == 2:
                print(f"{nome}: due risposte non valide ({e}), referto non valutato")
    return None


def main() -> None:
    conf, ia = carica(RADICE / "config"), servizio_ia()
    imp = impostazioni()
    if imp.ia_adattatore == "registrato":
        print("ATTENZIONE: adattatore «registrato». Questi numeri NON misurano un modello.\n")
    pazienti = {p["id"]: p for p in json.loads((RADICE / "dati-test" / "pazienti.json").read_text("utf-8"))}
    per_referto: dict[str, list[dict]] = {}
    for nome, f in frasi_annotate():
        if len(sys.argv) < 2 or nome.split("/")[0] in sys.argv[1:]:
            per_referto.setdefault(nome, []).append(f)

    c, giusti, errori, tempi = Counter(), Counter(), [], []
    letti: list[list[dict]] = []
    for nome, frasi in per_referto.items():
        p = pazienti[nome.split("/")[0]]
        dati = (p["nome"], p["cognome"], p["codice_fiscale"], date.fromisoformat(p["data_nascita"]))
        inviate = {f["numero"]: pseudonimizza(f["testo"], *dati) for f in frasi}
        testo = ia.prepara_testo([(f["numero"], f["sezione"], inviate[f["numero"]]) for f in frasi])
        inizio = time.monotonic()
        try:
            estrazione = interroga(ia, testo, nome, c)
        except ServizioNonDisponibile as e:
            print(f"{nome}: {e}.\nMisura interrotta: i risultati riguardano solo i {len(letti)} referti già letti.\n")
            break
        tempi.append(time.monotonic() - inizio)
        letti.append(frasi)
        print(f"{len(letti)}/{len(per_referto)} {nome}", file=sys.stderr)
        if estrazione is None:
            continue
        risposta = estrazione.model_dump(mode="json")
        motivi = {x["frase"]: x["motivo"] for x in risposta["frasi_non_cliniche"]}
        for f in frasi:
            f_inviata = f | {"testo": inviate[f["numero"]]}
            trovati = [r for r in risposta["reperti"] if r["frase"] == f["numero"]]
            coppie = abbina(f["reperti"], trovati)
            verificate, copertura = controlla(f_inviata, trovati, motivi.get(f["numero"]), conf)
            in_coda = bool(verificate) or GRAVITA_COPERTURA.index(copertura) > 1
            c["attesi"] += len(f["reperti"])
            c["restituiti"] += len(trovati)
            c["trovati"] += len(coppie)
            sbagli = [f"omesso «{a['entita']}»" for a in f["reperti"] if not any(a is x for x, _ in coppie)]
            sbagli += [f"in più «{t['entita']}»" for t in trovati if not any(t is x for _, x in coppie)]
            for a, t in coppie:
                diversi = [k for k in ATTRIBUTI if a[k] != t[k]]
                diversi += ["sede"] if parole_piene(a["sede"] or "") != parole_piene(t["sede"] or "") else []
                giusti.update(k for k in (*ATTRIBUTI, "sede") if k not in diversi)
                diversi += ["follow_up"] if bool(a["follow_up"]) != bool(t["follow_up"]) else []
                sbagli += [f"{k} di «{a['entita']}»: atteso {a[k]}, restituito {t[k]}" for k in diversi]
            c["citazioni assenti dalla frase"] += sum(t["citazione"] not in f_inviata["testo"] for t in trovati)
            c["frasi senza errori"] += not sbagli
            c["frasi senza errori segnalate"] += not sbagli and in_coda and f["copertura"] == StatoCopertura.COPERTA
            c["errori"] += len(sbagli)
            c["errori segnalati"] += len(sbagli) if in_coda else 0
            errori += [(nome, f["numero"], s, "segnalata" if in_coda else "NON segnalata") for s in sbagli]

    print(f"Modello: {ia.nome_modello}")
    print(f"Referti {len(letti)} su {len(per_referto)}, frasi {sum(map(len, letti))}, reperti annotati {c['attesi']}\n")
    print(f"Reperti annotati trovati (completezza)   {quota(c['trovati'], c['attesi'])}")
    print(f"Reperti restituiti corretti (precisione) {quota(c['trovati'], c['restituiti'])}")
    for k in (*ATTRIBUTI, "sede"):
        print(f"  {k:<16} giusta/o in {quota(giusti[k], c['trovati'])}")
    print(f"Citazioni assenti dalla frase            {quota(c['citazioni assenti dalla frase'], c['restituiti'])}")
    print(f"Risposte fuori schema                    {c['risposte non valide']}")
    print(f"Errori in frasi segnalate dai controlli  {quota(c['errori segnalati'], c['errori'])}")
    print(f"Frasi senza errori segnalate lo stesso   {quota(c['frasi senza errori segnalate'], c['frasi senza errori'])}")
    if tempi:
        print(f"Tempo per referto                        medio {sum(tempi) / len(tempi):.1f} s, massimo {max(tempi):.1f} s (attese del servizio comprese)")
    print("\nErrori, da controllare a mano (una formulazione diversa può essere accettabile):" if errori else "\nNessun errore.")
    for nome, numero, testo, esito in errori:
        print(f"- {nome}, frase {numero}: {testo} | frase {esito}")


if __name__ == "__main__":
    main()

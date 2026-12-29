"""Controlla che configurazione, referti sintetici e annotazioni siano coerenti tra loro.

Uso:  python strumenti/valida_dati.py        (esce con codice 1 se trova errori)

I risultati attesi (fuori intervallo, regole, controlli falliti) sono scritti a mano nei
sorgenti; qui vengono ricalcolati e confrontati. Questo controllo non usa il codice del
backend: serve a garantire che il riferimento usato dai test sia giusto.
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from datetime import date
from pathlib import Path
from typing import Literal

import pdfplumber
import yaml
from pydantic import BaseModel, ConfigDict, model_validator

RADICE = Path(__file__).resolve().parent.parent
CONFIG, DATI = RADICE / "config", RADICE / "dati-test"
errori: list[str] = []
contatori: Counter = Counter()


def verifica(condizione: bool, messaggio: str) -> None:
    contatori["controlli"] += 1
    if not condizione:
        errori.append(messaggio)


def leggi(percorso: str):
    return yaml.safe_load((CONFIG / percorso).read_text("utf-8"))


# ------------------------------------------------------------------ schema delle regole
class Rigido(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=False)


class ParametroRegola(Rigido):
    loinc: str
    nome: str


class Variazione(Rigido):
    tipo: Literal["relativa", "assoluta"]
    soglia: float
    entro_giorni: int


class Regola(Rigido):
    codice: str
    versione: str
    parametro: ParametroRegola
    unita: str
    livello: Literal["critico", "variazione_rilevante"]
    sotto: float | None = None
    sopra: float | None = None
    variazione: Variazione | None = None
    fonte: str
    approvata_da: str
    approvata_il: date

    @model_validator(mode="after")
    def condizione(self):
        soglie = self.sotto is not None or self.sopra is not None
        if self.livello == "critico" and (not soglie or self.variazione):
            raise ValueError("una regola critica ha solo sotto e/o sopra")
        if self.livello == "variazione_rilevante" and (soglie or not self.variazione):
            raise ValueError("una regola di variazione ha solo variazione")
        return self


# ------------------------------------------------------------------ configurazione
def controlla_config():
    dizionario = {p["loinc"]: p for p in leggi("parametri.yaml")["parametri"]}
    grafie = leggi("parametri.yaml")["grafie_unita"]
    nomi = Counter(n.lower() for p in dizionario.values() for n in {p["nome"], *p["sinonimi"]})
    verifica(max(nomi.values()) == 1, f"nomi di parametri ambigui: {[n for n, k in nomi.items() if k > 1]}")
    for codice, p in dizionario.items():
        cifre = codice.replace("-", "")
        somma = sum(sum(divmod(int(c) * (2 if i % 2 == 0 else 1), 10)) for i, c in enumerate(reversed(cifre[:-1])))
        verifica((10 - somma % 10) % 10 == int(cifre[-1]), f"{codice}: cifra di controllo LOINC errata")
        for u, (lo, hi) in p["unita_ammesse"].items():
            verifica(u in grafie and lo < hi, f"{p['nome']}: unità {u} non valida")

    laboratori = {l["nome"]: l["intervalli"] for l in leggi("laboratori.yaml")["laboratori"]}
    for nome, intervalli in laboratori.items():
        verifica(set(intervalli) == set(dizionario), f"{nome}: intervalli mancanti o in più")

    regole = [Regola(**r) for r in leggi("regole/laboratorio.yaml")]
    coppie = Counter((r.codice, r.versione) for r in regole)
    verifica(max(coppie.values()) == 1, "coppia codice-versione ripetuta nelle regole")
    for r in regole:
        p = dizionario.get(r.parametro.loinc)
        verifica(p is not None and p["nome"] == r.parametro.nome, f"{r.codice}: parametro non nel dizionario")
        verifica(r.unita in p["unita_ammesse"], f"{r.codice}: unità non ammessa")
        if r.livello == "critico":   # le soglie critiche stanno fuori da tutti gli intervalli normali
            for lab in laboratori.values():
                for lo, hi in lab[r.parametro.loinc]:
                    verifica(r.sotto is None or lo is None or r.sotto < lo, f"{r.codice}: soglia bassa nella norma")
                    verifica(r.sopra is None or hi is None or r.sopra > hi, f"{r.codice}: soglia alta nella norma")

    contesto = leggi("contesto/it.yaml")
    viste: Counter = Counter()
    for categoria in ("pseudo_negazione", "negazione", "incertezza", "confronto", "raccomandazione"):
        for v in contesto[categoria]:
            viste[v["espressione"]] += 1
            verifica(v["espressione"] == v["espressione"].lower().strip(), f"espressione non normalizzata: {v}")
            if categoria in ("pseudo_negazione", "negazione", "incertezza"):
                verifica(v["direzione"] in ("avanti", "indietro", "entrambe") and v["finestra"] > 0, f"voce errata: {v}")
            if categoria in ("pseudo_negazione", "incertezza"):
                verifica(v["valore"] in ("probabile", "possibile"), f"certezza non ammessa: {v}")
            if categoria == "confronto":
                verifica(v["valore"] in ("nuovo", "invariato", "aumentato", "ridotto", "risolto"), f"confronto non ammesso: {v}")
    verifica(max(viste.values()) == 1, f"espressioni ripetute: {[e for e, k in viste.items() if k > 1]}")

    lessico = {g: f for sez in ("reperti", "organi") for g, f in leggi("lessico/it.yaml")[sez].items()}
    forme = Counter(f for ff in lessico.values() for f in ff)
    verifica(max(forme.values()) == 1, f"forme del lessico ripetute: {[f for f, k in forme.items() if k > 1]}")
    return dizionario, grafie, laboratori, regole, lessico


# ------------------------------------------------------------------ laboratorio
def controlla_laboratorio(serie, dizionario, laboratori, regole):
    """serie: annotazioni di laboratorio di un paziente in ordine di data."""
    precedenti: dict[str, tuple[date, float, str]] = {}
    for a in serie:
        if a["stato_atteso"] == "NON_INTERPRETATO":
            continue
        giorno = date.fromisoformat(a["data_esame"])
        for r in a["righe"]:
            dove = f"{a['file']} riga {r['riga']} ({r['parametro']})"
            if not r["leggibile"]:
                continue
            contatori["valori di laboratorio"] += 1
            v, lo, hi = r["valore"], r["range_min"], r["range_max"]
            fuori = (hi is not None and v > hi) or (lo is not None and v < lo)
            verifica(fuori == r["fuori_intervallo"], f"{dove}: fuori intervallo atteso {r['fuori_intervallo']}, calcolato {fuori}")

            falliti = ["L1"] if "L1" in r["controlli_falliti"] else []   # si vede solo nel file
            p = dizionario.get(r["loinc"])
            if p is None or r["unita"] not in p["unita_ammesse"]:
                falliti.append("L2")
            else:
                pmin, pmax = p["unita_ammesse"][r["unita"]]
                if not pmin <= v <= pmax:
                    falliti.append("L3")
                if [lo, hi] not in laboratori[a["laboratorio"]][r["loinc"]]:
                    falliti.append("L4")
            segno = "H" if hi is not None and v > hi else "L" if lo is not None and v < lo else None
            if r["indicatore"] != segno:
                falliti.append("L5")
            verifica(falliti == r["controlli_falliti"], f"{dove}: controlli attesi {r['controlli_falliti']}, calcolati {falliti}")

            applicate, unita_diversa = [], False
            for g in (g for g in regole if g.parametro.loinc == r["loinc"]):
                if g.unita != r["unita"]:
                    unita_diversa = True
                elif g.livello == "critico":
                    if (g.sotto is not None and v < g.sotto) or (g.sopra is not None and v > g.sopra):
                        applicate.append(g.codice)
                elif r["loinc"] in precedenti:
                    quando, prima, unita = precedenti[r["loinc"]]
                    scarto = abs(v - prima) / (prima if g.variazione.tipo == "relativa" else 1)
                    if unita == r["unita"] and (giorno - quando).days <= g.variazione.entro_giorni and scarto > g.variazione.soglia:
                        applicate.append(g.codice)
            verifica(applicate == r["regole"], f"{dove}: regole attese {r['regole']}, calcolate {applicate}")
            verifica(unita_diversa == r["unita_diversa_dalla_regola"], f"{dove}: unità rispetto alla regola")
            contatori["regole applicate"] += len(applicate)
            if r["loinc"]:
                precedenti[r["loinc"]] = (giorno, v, r["unita"])


def controlla_fhir(percorso: Path) -> None:
    from fhir.resources.bundle import Bundle   # modelli della versione R5
    try:
        Bundle.model_validate_json(percorso.read_text("utf-8"))
        contatori["file FHIR R5 validati"] += 1
    except ValueError as e:
        verifica(False, f"{percorso.name}: non conforme a FHIR R5: {e}")


def controlla_file_laboratorio(percorso, a, grafie):
    """Il contenuto del file coincide con l'annotazione, riletto con librerie diverse dal generatore."""
    if a["stato_atteso"] == "NON_INTERPRETATO":
        return
    if percorso.suffix == ".json":
        controlla_fhir(percorso)
        lette = []
        for e in json.loads(percorso.read_text("utf-8"))["entry"]:
            q = e["resource"]["valueQuantity"]
            lette.append((e["resource"]["code"]["text"], q["value"], q["unit"]))
    else:
        mod = yaml.safe_load((CONFIG / "modelli-lettura" / f"{a['modello']}.yaml").read_text("utf-8"))
        if percorso.suffix == ".pdf":
            with pdfplumber.open(percorso) as pdf:
                tab = [r for pagina in pdf.pages for r in (pagina.extract_table() or [])]
        else:
            tab = [r for r in csv.reader(percorso.read_text("utf-8").splitlines(), delimiter=mod["separatore"])]
        teste = [c["intestazione"] for c in mod["colonne"]]
        verifica(teste in tab, f"{a['file']}: intestazione diversa dal modello {a['modello']}")
        campi = [c["campo"] for c in mod["colonne"]]
        lette = []
        for riga in tab[tab.index(teste) + 1:]:
            c = dict(zip(campi, riga))
            m = re.fullmatch(r"[<>]?\s*(\d+(?:\.\d+)?)", c["valore"].replace(mod["numeri"]["decimale"], "."))
            lette.append((c["parametro"], float(m[1]) if m else None, c["unita"]))
    attese = [(r["parametro"], r["valore"], r["unita"]) for r in a["righe"]]
    verifica(lette == attese, f"{a['file']}: contenuto del file diverso dall'annotazione")


# ------------------------------------------------------------------ imaging
def termini(testo: str, lessico: dict) -> set[str]:
    """Gruppi del lessico presenti nel testo; le forme più lunghe si cercano per prime."""
    resto, trovati = testo.lower(), set()
    for forma, gruppo in sorted(((f, g) for g, ff in lessico.items() for f in ff), key=lambda x: -len(x[0])):
        nuovo = re.sub(rf"(?<!\w){re.escape(forma)}(?!\w)", "#", resto)
        if nuovo != resto:
            trovati.add(gruppo)
            resto = nuovo
    return trovati


def quantita(testo: str, unita: list[str]) -> set[str]:
    alternative = "|".join(re.escape(u) for u in sorted(unita, key=len, reverse=True))
    return {re.sub(r"\s+", " ", m) for m in re.findall(rf"(?<![\w/])\d+(?:,\d+)?\s*(?:{alternative})(?!\w)", testo)}


def testo_del_file(percorso: Path) -> str:
    if percorso.suffix == ".pdf":
        with pdfplumber.open(percorso) as pdf:
            grezzo = "\n".join(p.extract_text() for p in pdf.pages)
    else:
        grezzo = percorso.read_text("utf-8")
    return re.sub(r"\s+", " ", grezzo)


def controlla_imaging(percorso, a, lessico, unita, date_referti):
    testo, posizione = testo_del_file(percorso), 0
    for f in a["frasi"]:
        dove = f"{a['file']} frase {f['numero']}"
        contatori["frasi"] += 1
        trovata = testo.find(f["testo"], posizione)
        verifica(trovata >= 0, f"{dove}: non trovata nel file, o fuori ordine")
        posizione = max(posizione, trovata + len(f["testo"]))
        gruppi, misure = termini(f["testo"], lessico), quantita(f["testo"], unita)
        if f["copertura"] == "NON_CLINICA":
            verifica(f["sezione"] != "CONCLUSIONI" and not gruppi and not misure and not f["reperti"],
                     f"{dove}: non può essere non clinica ({gruppi or misure})")
            continue
        verifica(bool(f["reperti"]), f"{dove}: coperta ma senza reperti")
        dati = " | ".join(" | ".join(filter(None, (r["entita"], r["sede"], r["follow_up"]))) for r in f["reperti"])
        verifica(gruppi <= termini(dati, lessico), f"{dove}: termini non estratti {gruppi - termini(dati, lessico)}")
        verifica(misure <= quantita(dati, unita), f"{dove}: misure non estratte {misure - quantita(dati, unita)}")
        for r in f["reperti"]:
            contatori["reperti"] += 1
            contatori[f"polarità {r['polarita']}"] += 1
            contatori[f"certezza {r['certezza']}"] += 1
            contatori["con confronto"] += r["confronto"] is not None
            contatori["con follow-up"] += r["follow_up"] is not None
            verifica(f["testo"][r["inizio_in_frase"]:r["fine_in_frase"]] == r["citazione"], f"{dove}: posizione della citazione")
            verifica(r["entita"].lower() in f["testo"].lower(), f"{dove}: entità «{r['entita']}» non nella frase")
            if r["data_confronto"]:
                d = date.fromisoformat(r["data_confronto"])
                verifica(f"{d:%d/%m/%Y}" in f["testo"], f"{dove}: data del confronto non nella frase")
                verifica(d in date_referti and d < date.fromisoformat(a["data_esame"]),
                         f"{dove}: esame di confronto non nel fascicolo")


# ------------------------------------------------------------------ principale
def main() -> int:
    dizionario, grafie, laboratori, regole, lessico = controlla_config()
    unita = leggi("testo/it.yaml")["unita_nel_testo"]
    for p in json.loads((DATI / "pazienti.json").read_text("utf-8")):
        cartella = DATI / "referti" / p["id"]
        for nome in p["referti"]:
            contatori["referti"] += 1
            verifica((cartella / nome).is_file(), f"{p['id']}/{nome}: file mancante")
        if p["uso"] == "prestazioni":
            verifica(len(p["referti"]) == 20, "il set per i tempi deve avere 20 referti")
            for f in cartella.glob("*.json"):
                controlla_fhir(f)
            continue
        annotazioni = [json.loads(f.read_text("utf-8")) for f in sorted((DATI / "annotazioni" / p["id"]).glob("*.json"))]
        verifica(sorted(a["file"] for a in annotazioni) == p["referti"], f"{p['id']}: annotazioni e referti non corrispondono")
        lab = sorted((a for a in annotazioni if a["tipo"] == "LABORATORIO"), key=lambda a: a["data_esame"])
        controlla_laboratorio(lab, dizionario, laboratori, regole)
        for a in lab:
            controlla_file_laboratorio(cartella / a["file"], a, grafie)
        immagini = [a for a in annotazioni if a["tipo"] == "IMAGING"]
        date_referti = {date.fromisoformat(a["data_esame"]) for a in immagini}
        for a in immagini:
            controlla_imaging(cartella / a["file"], a, lessico, unita, date_referti)
    for nome, quanti in contatori.items():
        print(f"{nome:28} {quanti}")
    print(f"\n{'ERRORI: ' + str(len(errori)) if errori else 'Nessun errore.'}")
    for e in errori:
        print(" -", e)
    return 1 if errori else 0


if __name__ == "__main__":
    sys.exit(main())

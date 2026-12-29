"""Genera i referti sintetici e le annotazioni a partire da dati-test/sorgenti/.

Uso:  python strumenti/genera_dati.py

Ogni frase e ogni riga di laboratorio è scritta una sola volta nei file sorgente,
insieme al risultato atteso: referto e annotazione non possono quindi divergere.
La generazione è ripetibile: a parità di sorgenti produce file identici.
"""
from __future__ import annotations

import csv
import io
import json
import random
import shutil
import uuid
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

RADICE = Path(__file__).resolve().parent.parent
CONFIG, DATI = RADICE / "config", RADICE / "dati-test"
SORGENTI, REFERTI, ANNOTAZIONI = DATI / "sorgenti", DATI / "referti", DATI / "annotazioni"
SEZIONI = ("TECNICA", "REPERTI", "CONCLUSIONI")
NOTA = "documento sintetico, dati inventati a scopo didattico"
STRUTTURA = "Radiologia Esempio"
ROMA = ZoneInfo("Europe/Rome")
# UCUM: codici delle unità per le risorse FHIR.
UCUM = {"10^3/µL": "10*3/uL", "INR": "{INR}"}


# --------------------------------------------------------------------- anagrafica
def codice_fiscale(nome: str, cognome: str, sesso: str, nascita: date) -> str:
    """Codice con la forma di un codice fiscale ma con comune di nascita X000, che non esiste:
    non può quindi appartenere a una persona reale."""
    def cons(s): return [c for c in s.upper() if c.isalpha() and c not in "AEIOU"]
    def voc(s): return [c for c in s.upper() if c in "AEIOU"]
    c, n = cons(cognome), cons(nome)
    if len(n) > 3:
        n = [n[0], n[2], n[3]]
    parte = "".join((c + voc(cognome) + list("XXX"))[:3] + (n + voc(nome) + list("XXX"))[:3])
    giorno = nascita.day + (40 if sesso == "F" else 0)
    parte += f"{nascita:%y}{'ABCDEHLMPRST'[nascita.month - 1]}{giorno:02d}X000"
    dispari = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                       [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21,
                        2, 4, 18, 20, 11, 3, 6, 8, 12, 14, 16, 10, 22, 25, 24, 23]))
    pari = {ch: (int(ch) if ch.isdigit() else ord(ch) - 65) for ch in dispari}
    somma = sum((dispari if i % 2 == 0 else pari)[ch] for i, ch in enumerate(parte))
    return parte + chr(65 + somma % 26)


# --------------------------------------------------------------------- imaging
def intestazione(ref: dict, paz: dict) -> list[str]:
    firma = datetime.fromisoformat(ref["data_firma"])
    return [
        f"Nota: {NOTA}",
        f"Struttura: {STRUTTURA}",
        f"Paziente: {paz['nome']} {paz['cognome']}",
        f"Codice fiscale: {paz['codice_fiscale']}",
        f"Data di nascita: {paz['data_nascita']:%d/%m/%Y}",
        f"Esame: {ref['esame']}",
        f"Data esame: {ref['data_esame']:%d/%m/%Y}",
        f"Medico radiologo: {ref['autore']}",
        f"Firmato il: {firma:%d/%m/%Y %H:%M}",
    ]


def scrivi_txt(percorso: Path, ref: dict, paz: dict) -> None:
    blocchi = ["\n".join(intestazione(ref, paz))]
    blocchi += [f"{s}\n" + " ".join(f["t"] for f in ref[s]) for s in SEZIONI]
    percorso.write_bytes(("\n\n".join(blocchi) + "\n").encode("utf-8"))


def stili() -> dict:
    if "Vera" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Vera", "Vera.ttf"))      # font inclusi in reportlab
        pdfmetrics.registerFont(TTFont("Vera-B", "VeraBd.ttf"))
    testo = ParagraphStyle("testo", fontName="Vera", fontSize=10, leading=14.5, alignment=TA_LEFT)
    return {
        "testo": testo,
        "meta": ParagraphStyle("meta", parent=testo, fontSize=9, leading=13),
        "sezione": ParagraphStyle("sezione", parent=testo, fontName="Vera-B", fontSize=10.5,
                                  textColor=colors.HexColor("#1f4e79"), spaceBefore=10, spaceAfter=3),
    }


def salva_pdf(percorso: Path, titolo: str, contenuto: list) -> None:
    SimpleDocTemplate(str(percorso), pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm,
                      topMargin=20 * mm, bottomMargin=20 * mm, title=titolo, author="Dati sintetici RefertIA",
                      invariant=1).build(contenuto)


def protetto(testo: str) -> str:
    return testo.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def scrivi_pdf_testo(percorso: Path, ref: dict, paz: dict) -> None:
    st = stili()
    contenuto = [Paragraph(protetto(r), st["meta"]) for r in intestazione(ref, paz)]
    for s in SEZIONI:
        contenuto += [Paragraph(s, st["sezione"]),
                      Paragraph(protetto(" ".join(f["t"] for f in ref[s])), st["testo"])]
    salva_pdf(percorso, ref["esame"], contenuto)


def annota_imaging(ref: dict) -> dict:
    frasi = []
    for sezione in SEZIONI:
        for f in ref[sezione]:
            testo = f["t"]
            reperti = []
            for r in f.get("r", []):
                citazione = r.get("q", testo[:-1])
                inizio = testo.index(citazione)
                reperti.append({
                    "entita": r["e"], "sede": r.get("s"), "polarita": r.get("p", "PRESENTE"),
                    "certezza": r.get("c", "CERTO"), "confronto": r.get("k"),
                    "data_confronto": r["d"].isoformat() if "d" in r else None,
                    "follow_up": r.get("f"), "citazione": citazione,
                    "inizio_in_frase": inizio, "fine_in_frase": inizio + len(citazione),
                })
            frasi.append({"numero": len(frasi) + 1, "sezione": sezione, "testo": testo,
                          "copertura": "NON_CLINICA" if "nc" in f else "COPERTA",
                          "motivo": f.get("nc"), "reperti": reperti})
    return {"file": ref["file"], "tipo": "IMAGING", "esame": ref["esame"],
            "data_esame": ref["data_esame"].isoformat(), "autore": ref["autore"],
            "data_firma": datetime.fromisoformat(ref["data_firma"]).isoformat(timespec="minutes"),
            "frasi": frasi}


# --------------------------------------------------------------------- laboratorio
def numero(n, decimale: str) -> str:
    return "" if n is None else str(n).replace(".", decimale)


def intervallo(minimo, massimo) -> str:
    if minimo is None:
        return f"< {numero(massimo, ',')}"
    if massimo is None:
        return f"> {numero(minimo, ',')}"
    return f"{numero(minimo, ',')} - {numero(massimo, ',')}"


def opzioni(riga: list) -> dict:
    return riga[6] if len(riga) > 6 else {}


def modello(codice: str) -> dict:
    return yaml.safe_load((CONFIG / "modelli-lettura" / f"{codice}.yaml").read_text("utf-8"))


def metadati(ref: dict, paz: dict, mod: dict) -> list[tuple[str, str]]:
    valori = {
        "laboratorio": ref["laboratorio"], "paziente": f"{paz['nome']} {paz['cognome']}",
        "codice_fiscale": paz["codice_fiscale"],
        "data_nascita": paz["data_nascita"].strftime(mod["formato_data"]),
        "data_esame": ref["data_esame"].strftime(mod["formato_data"]), "autore": ref["autore"],
        "data_firma": datetime.fromisoformat(ref["data_firma"]).strftime(mod["formato_data_ora"]),
    }
    return [(etichetta, valori[campo]) for campo, etichetta in mod["metadati"].items()]


def righe_tabella(ref: dict, mod: dict, loinc: dict) -> list[list[str]]:
    dec = mod["numeri"]["decimale"]
    righe = []
    for r in ref["righe"]:
        nome, valore, unita, minimo, massimo, segno = r[:6]
        celle = {
            "parametro": nome, "loinc": loinc.get(nome, ""), "valore": valore.replace(".", dec),
            "unita": unita, "intervallo": intervallo(minimo, massimo),
            "minimo": numero(minimo, dec), "massimo": numero(massimo, dec),
            "indicatore": {None: "", "H": mod["indicatori"]["alto"][0], "L": mod["indicatori"]["basso"][0]}[segno],
        }
        righe.append([celle[c["campo"]] for c in mod["colonne"]] + [""] * opzioni(r).get("celle_extra", 0))
    return righe


def scrivi_csv(percorso: Path, ref: dict, paz: dict, loinc: dict) -> None:
    mod = modello(ref["modello"])
    testo = io.StringIO()
    w = csv.writer(testo, delimiter=mod["separatore"], lineterminator="\n")
    w.writerow(["nota" if mod["separatore"] == "," else "Nota", NOTA.replace(",", ":")])
    w.writerows(metadati(ref, paz, mod))
    testo.write("\n")
    teste, righe = [c["intestazione"] for c in mod["colonne"]], righe_tabella(ref, mod, loinc)
    if ref.get("non_interpretato"):  # stesse colonne in un ordine non previsto
        ordine = [0, 3, 1, 4, 2]
        teste, righe = [teste[i] for i in ordine], [[r[i] for i in ordine] for r in righe]
    w.writerow(teste)
    w.writerows(righe)
    percorso.write_bytes(testo.getvalue().encode("utf-8"))


def scrivi_pdf_tabella(percorso: Path, ref: dict, paz: dict, loinc: dict) -> None:
    mod, st = modello(ref["modello"]), stili()
    tabella = Table([[c["intestazione"] for c in mod["colonne"]]] + righe_tabella(ref, mod, loinc),
                    colWidths=[48 * mm, 26 * mm, 24 * mm, 44 * mm, 24 * mm], repeatRows=1)
    tabella.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Vera", 9), ("FONT", (0, 0), (-1, 0), "Vera-B", 8.5),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#8a8a8a")),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dce6f1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    intest = [Paragraph(protetto(f"{k}: {v}"), st["meta"])
              for k, v in [("Nota", NOTA)] + metadati(ref, paz, mod)]
    salva_pdf(percorso, "Esami di laboratorio", intest + [Spacer(1, 8 * mm), tabella])


def scrivi_fhir(percorso: Path, ref: dict, paz: dict, dizionario: dict) -> None:
    """Bundle FHIR R5 di tipo "collection" con una risorsa Observation per ogni valore."""
    def quantita(v, unita):
        return {"value": float(v), "unit": unita, "system": "http://unitsofmeasure.org",
                "code": UCUM.get(unita, unita)}
    firma = datetime.fromisoformat(ref["data_firma"]).replace(tzinfo=ROMA).isoformat()
    voci = []
    for i, r in enumerate(ref["righe"], 1):
        nome, valore, unita, minimo, massimo, segno = r[:6]
        ident = str(uuid.uuid5(uuid.NAMESPACE_URL, f"refertia/{percorso.name}/{i}"))
        oss = {
            "resourceType": "Observation", "id": ident,
            "meta": {"tag": [{"system": "http://terminology.hl7.org/CodeSystem/v3-ActReason",
                              "code": "HTEST", "display": "test health data"}]},
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                      "code": "laboratory", "display": "Laboratory"}]}],
            "code": {"coding": [{"system": "http://loinc.org", "code": dizionario[nome]["loinc"],
                                 "display": dizionario[nome]["nome_loinc"]}], "text": nome},
            "subject": {"identifier": {"value": paz["codice_fiscale"]},
                        "display": f"{paz['nome']} {paz['cognome']}"},
            "effectiveDateTime": ref["data_esame"].isoformat(), "issued": firma,
            "performer": [{"display": ref["autore"]}, {"type": "Organization", "display": ref["laboratorio"]}],
            "valueQuantity": quantita(valore, unita),
        }
        if segno:
            oss["interpretation"] = [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": segno, "display": {"H": "High", "L": "Low"}[segno]}]}]
        limiti = {k: quantita(v, unita) for k, v in (("low", minimo), ("high", massimo)) if v is not None}
        oss["referenceRange"] = [limiti]
        voci.append({"fullUrl": f"urn:uuid:{ident}", "resource": oss})
    bundle = {"resourceType": "Bundle", "type": "collection", "timestamp": firma, "entry": voci}
    percorso.write_bytes((json.dumps(bundle, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))


def annota_laboratorio(ref: dict, loinc: dict) -> dict:
    righe = []
    for i, r in enumerate(ref["righe"], 1):
        o = opzioni(r)
        operatore, valore = None, r[1]
        if valore[0] in "<>":
            operatore, valore = valore[0], valore[1:].strip()
        righe.append({
            "riga": i, "parametro": r[0], "loinc": loinc.get(r[0]),
            "leggibile": not o.get("illeggibile", False),
            "operatore": operatore, "valore": None if o.get("illeggibile") else float(valore),
            "unita": r[2], "range_min": r[3], "range_max": r[4], "indicatore": r[5],
            "fuori_intervallo": o.get("fuori", False), "regole": o.get("regole", []),
            "controlli_falliti": o.get("falliti", []),
            "unita_diversa_dalla_regola": o.get("unita_non_corrispondente", False),
        })
    return {"file": ref["file"], "tipo": "LABORATORIO", "modello": ref["modello"],
            "laboratorio": ref["laboratorio"], "requisito": ref.get("requisito"),
            "data_esame": ref["data_esame"].isoformat(), "autore": ref["autore"],
            "data_firma": datetime.fromisoformat(ref["data_firma"]).isoformat(timespec="minutes"),
            "stato_atteso": "NON_INTERPRETATO" if ref.get("non_interpretato") else "COMPLETATA",
            "righe": righe}


# --------------------------------------------------------------------- set per i tempi
def paziente_prestazioni(altri: list[dict], laboratori: dict, dizionario: dict) -> dict:
    """20 referti (10 di laboratorio, 10 di imaging) per RNF-PRE-01. Servono solo a misurare
    i tempi: le frasi sono riprese a caso dagli altri pazienti e non formano un caso clinico."""
    rnd = random.Random(70)
    esami = [r for p in altri for r in p["imaging"]]
    giorno, imaging, laboratorio = date(2025, 1, 15), [], []
    for i in range(1, 21):
        giorno += timedelta(days=rnd.randint(20, 35))
        comune = {"data_esame": giorno, "data_firma": f"{giorno} {rnd.randint(8, 17):02d}:{rnd.randint(0, 59):02d}"}
        if i % 2:
            mod = ["csv-punto-e-virgola", "csv-virgola", "pdf-tabella", "fhir", "csv-virgola"][(i // 2) % 5]
            est = {"fhir": "json", "pdf-tabella": "pdf"}.get(mod, "csv")
            lab = "Laboratorio Beta" if mod == "csv-virgola" else "Laboratorio Alfa"
            righe = []
            for p in dizionario.values():
                lo, hi = laboratori[lab][p["loinc"]][-1]
                base = lo if lo is not None else 0.0
                v = round(base + (hi - base) * rnd.uniform(0.1, 1.15), 0 if hi >= 100 else 1)
                v = int(v) if hi >= 100 else v
                righe.append([p["nome"], str(v), next(iter(p["unita_ammesse"])), lo, hi,
                              "H" if v > hi else "L" if lo is not None and v < lo else None])
            laboratorio.append(comune | {"file": f"{i:02d}_laboratorio_{giorno}.{est}", "modello": mod,
                                         "laboratorio": lab, "autore": "Dott. Bruno Esempio", "righe": righe})
        else:
            titolo = rnd.choice(["TC torace", "TC addome", "Ecografia addome"])
            nome = titolo.lower().replace(" ", "-")
            ref = comune | {"file": f"{i:02d}_{nome}_{giorno}.{'pdf' if i % 4 else 'txt'}", "esame": titolo,
                            "autore": "Dott.ssa Laura Esempio"}
            for s, quante in zip(SEZIONI, (1, 7, 2)):
                scelte = [f for r in esami for f in r[s] if f.get("nc") != "DATO_AMMINISTRATIVO"
                          and not any("d" in x for x in f.get("r", []))]
                ref[s] = rnd.sample(scelte, quante)
            imaging.append(ref)
    return {"id": "paziente-05", "uso": "prestazioni", "imaging": imaging, "laboratorio": laboratorio,
            "anagrafica": {"nome": "Carla", "cognome": "Neri", "sesso": "F", "data_nascita": date(1949, 2, 7)}}


def scrivi_docx_rifiutato(percorso: Path) -> None:
    """Un DOCX valido, che l'import deve rifiutare (RF-IMP-02)."""
    parti = {
        "[Content_Types].xml": '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/document.xml": f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Nota: {NOTA}. Formato non ammesso.</w:t></w:r></w:p></w:body></w:document>',
    }
    with zipfile.ZipFile(percorso, "w", zipfile.ZIP_DEFLATED) as z:
        for nome, testo in parti.items():
            z.writestr(zipfile.ZipInfo(nome, (2026, 1, 1, 0, 0, 0)), testo)


# --------------------------------------------------------------------- principale
def main() -> None:
    dizionario = {p["nome"]: p for p in yaml.safe_load((CONFIG / "parametri.yaml").read_text("utf-8"))["parametri"]}
    loinc = {n: p["loinc"] for n, p in dizionario.items()}
    laboratori = {l["nome"]: l["intervalli"]
                  for l in yaml.safe_load((CONFIG / "laboratori.yaml").read_text("utf-8"))["laboratori"]}
    pazienti = [yaml.safe_load(f.read_text("utf-8")) for f in sorted(SORGENTI.glob("*.yaml"))]
    pazienti.append(paziente_prestazioni(pazienti, laboratori, dizionario))

    for cartella in (REFERTI, ANNOTAZIONI):
        shutil.rmtree(cartella, ignore_errors=True)
    elenco = []
    for p in pazienti:
        paz = p["anagrafica"]
        paz["codice_fiscale"] = codice_fiscale(paz["nome"], paz["cognome"], paz["sesso"], paz["data_nascita"])
        dest = REFERTI / p["id"]
        dest.mkdir(parents=True)
        for ref in p["imaging"]:
            (scrivi_pdf_testo if ref["file"].endswith(".pdf") else scrivi_txt)(dest / ref["file"], ref, paz)
        for ref in p["laboratorio"]:
            if ref["modello"] == "fhir":
                scrivi_fhir(dest / ref["file"], ref, paz, dizionario)
            elif ref["modello"] == "pdf-tabella":
                scrivi_pdf_tabella(dest / ref["file"], ref, paz, loinc)
            else:
                scrivi_csv(dest / ref["file"], ref, paz, loinc)
        if p["uso"] == "casi-limite":
            scrivi_docx_rifiutato(dest / "05_formato-non-ammesso.docx")
        if p["uso"] != "prestazioni":
            ann = ANNOTAZIONI / p["id"]
            ann.mkdir(parents=True)
            for a in [annota_imaging(r) for r in p["imaging"]] + [annota_laboratorio(r, loinc) for r in p["laboratorio"]]:
                (ann / f"{a['file']}.json").write_text(json.dumps(a, ensure_ascii=False, indent=2) + "\n", "utf-8")
        elenco.append({"id": p["id"], "uso": p["uso"], "nome": paz["nome"], "cognome": paz["cognome"],
                       "codice_fiscale": paz["codice_fiscale"], "data_nascita": paz["data_nascita"].isoformat(),
                       "referti": sorted(r["file"] for r in p["imaging"] + p["laboratorio"])})
    (DATI / "pazienti.json").write_text(json.dumps(elenco, ensure_ascii=False, indent=2) + "\n", "utf-8")
    print(f"{len(elenco)} pazienti, {sum(len(p['referti']) for p in elenco)} referti generati")


if __name__ == "__main__":
    main()

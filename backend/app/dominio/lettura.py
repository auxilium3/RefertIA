"""Lettura dei referti in testo libero: intestazione, sezioni e frasi numerate (RF-EST-01)."""

from __future__ import annotations

import re

from .etichette import Etichette, e_un_codice, leggi_data
from .tipi import FraseReferto, Metadati, Sezione

# «Dott.ssa Laura Esempio» su una riga propria: solo il titolo e parole con l'iniziale maiuscola.
_MEDICO = re.compile(r"(?:Dott|Dr|Prof)\.?(?:\s?ssa)?\.?(?:\s+(?:Dott|Dr)\.?(?:ssa)?)?(?:\s+[A-ZÀ-Ý][\w'’\-]*\.?){1,4}")
_NUMERO_DI_PAGINA = re.compile(r"(?:pag(?:ina)?\.?\s*)?\d+\s*(?:/|di)\s*\d+|pag(?:ina)?\.?\s*\d+", re.IGNORECASE)
_FINE_DEL_QUESITO = re.compile(r"[.!?”»\"]+(?=\s|$)")
# Nel corpo del referto un'etichetta vale solo per questi campi: «Esame: eseguito a letto» è una frase.
_FUORI_TESTA = ("codice_fiscale", "data_nascita", "data_esame", "data_firma", "autore")

# Prime metà delle parole composte: se la riga finisce con una di queste, il trattino fa parte della parola.
_COMPOSTE = ("antero", "postero", "latero", "medio", "supero", "infero", "baso", "apico", "pleuro", "cranio", "toraco")


def _unisci(righe: list[str]) -> str:
    """Riunisce le righe di un capoverso; «versa-» seguito da «mento» torna «versamento»."""
    testo = righe[0]
    for riga in righe[1:]:
        spezzata = re.search(r"([^\W\d_]{2,})-$", testo)
        if spezzata and riga[0].islower():
            testo = (testo if spezzata[1].lower() in _COMPOSTE else testo[:-1]) + riga
        else:
            testo += f" {riga}"
    return testo


def _margini(pagine: list[list[str]]) -> set[str]:
    """Righe ripetute identiche in cima o in fondo a ogni pagina. Una riga che finisce con il punto è una frase
    e resta nel referto."""
    if len(pagine) < 2:
        return set()
    bordi = [{*p[:4], *p[-4:]} for p in pagine]
    return {r for r in set.intersection(*bordi) if not r.endswith((".", ":"))}


class LettoreTesto:
    def __init__(self, configurazione: dict):
        self._etichette = Etichette(configurazione["intestazione"])
        self._sezioni = {t.lower(): Sezione(s) for s, titoli in configurazione["sezioni"].items() for t in titoli}
        self._abbreviazioni = {a.lower() for a in configurazione["abbreviazioni"]}
        firme = "|".join(re.escape(f) for f in sorted(configurazione["firma"], key=len, reverse=True))
        self._firma = re.compile(rf"(?:{firme})(?:\s+da)?\s*[:,.]?\s*(?P<resto>.*)", re.IGNORECASE)
        quesiti = "|".join(re.escape(q) for q in sorted(configurazione["quesito"], key=len, reverse=True))
        self._quesito = re.compile(rf"(?:{quesiti})\s*:", re.IGNORECASE)
        self._esami = {parola for parole in configurazione["modalita"].values() for parola in parole}
        self._distretti = set(configurazione["parole_del_titolo"])

    def leggi(self, grezzo: str) -> tuple[Metadati, str, list[FraseReferto]]:
        """Restituisce metadati, testo estratto e frasi. Le posizioni si riferiscono al testo estratto,
        in cui le righe spezzate dall'impaginazione sono riunite. Le pagine sono separate da «\\f».

        I dati del referto si cercano prima in testa e poi nel resto: molti referti hanno data, medico e firma
        in fondo (RF-IMP-08). Le righe riconosciute restano nel testo, ma non diventano frasi."""
        valori: dict[str, str] = {}
        # Ogni blocco è un titolo («titolo»), un capoverso («testo») o una riga senza contenuto clinico («fuori»).
        blocchi: list[tuple[str, Sezione | None, str]] = []
        sezione: Sezione | None = None
        testa: list[str] = []
        paragrafo: list[str] = []
        in_testa, dopo_la_firma, nel_quesito, nella_nota = True, False, False, False

        def chiudi():
            if paragrafo:
                blocchi.append(("testo", sezione, _unisci(paragrafo)))
                paragrafo.clear()

        pagine = [
            [r.strip() for r in p.split("\n")]
            for p in grezzo.replace("\r\n", "\n").replace("\r", "\n").replace("\xa0", " ").split("\f")
        ]
        margini = _margini([[r for r in p if r] for p in pagine])
        a_margine: list[str] = []
        for riga in (r for p in pagine for r in p):
            if riga in margini or (len(pagine) > 1 and _NUMERO_DI_PAGINA.fullmatch(riga)):
                if riga in margini and riga not in a_margine:
                    a_margine.append(riga)
                continue
            if self._quesito.match(riga.replace("’", "'")) or (nel_quesito and riga[:1].islower()):
                # Il quesito arriva fino al punto o alle virgolette; quello che segue è di nuovo referto.
                chiudi()
                fine = _FINE_DEL_QUESITO.search(riga)
                nel_quesito = fine is None
                blocchi.append(("fuori", sezione, riga[: fine.end()] if fine else riga))
                riga = riga[fine.end() :].strip() if fine else ""
            else:
                nel_quesito = False
            if nella_nota and riga[:1].islower():  # la nota in cima al referto va a capo
                testa.append(riga)
                continue
            nella_nota = False
            titolo, resto = self._titolo(riga)
            if titolo:
                chiudi()
                sezione, in_testa, dopo_la_firma = titolo, False, False
                blocchi.append(("titolo", titolo, riga.removesuffix(resto).strip()))
                if resto:
                    paragrafo.append(resto)
            elif not riga:
                chiudi()
            elif in_testa and (trovati := self._etichette.trova(riga)):
                valori |= {c: v for c, v in trovati.items() if v or c not in valori}
                testa.append(riga)
                nella_nota = trovati.keys() <= {"nota", "struttura", "non_usati"}
            elif in_testa and "esame" not in valori and self._nome_dell_esame(riga):
                valori["esame"] = riga
                testa.append(riga)
            elif not in_testa and (trovati := self._in_fondo(riga)):
                chiudi()
                valori = trovati | valori  # quello che è scritto in testa ha la precedenza
                blocchi.append(("fuori", sezione, riga))
            elif not in_testa and (medico := self._firmatario(riga, paragrafo, dopo_la_firma)) is not None:
                chiudi()
                if medico:
                    valori.setdefault("autore", medico)
                dopo_la_firma = True
                blocchi.append(("fuori", sezione, riga))
            else:
                # Prima dei titoli, e negli elenchi puntati, ogni riga è una frase a sé.
                if in_testa or riga.startswith(("- ", "• ", "* ", "– ")):
                    chiudi()
                paragrafo.append(riga)
        chiudi()
        for riga in a_margine:  # l'intestazione della struttura può contenere anche i dati del paziente
            valori = self._etichette.trova(riga) | valori
            blocchi.append(("fuori", None, riga))

        esame, firma, nascita = (leggi_data(valori.get(c)) for c in ("data_esame", "data_firma", "data_nascita"))
        metadati = Metadati(
            **{c: valori.get(c) or None for c in ("paziente", "codice_fiscale", "esame", "autore")},
            data_nascita=nascita and nascita.date(),
            data_esame=esame and esame.date(),
            data_firma=firma,
        )
        testo = "\n".join(testa) + "\n" if testa else ""
        frasi: list[FraseReferto] = []
        for genere, sez, contenuto in blocchi:
            if genere == "titolo":
                testo += f"\n{contenuto}\n"
                continue
            base = len(testo)
            testo += contenuto + "\n"
            for inizio, fine in self._dividi(contenuto) if genere == "testo" else ():
                frasi.append(FraseReferto(len(frasi) + 1, base + inizio, base + fine, sez, contenuto[inizio:fine]))
        return metadati, testo, frasi

    def _titolo(self, riga: str) -> tuple[Sezione | None, str]:
        """Riconosce «REPERTI», «Reperti:» e «Reperti: testo sulla stessa riga»."""
        nome, due_punti, resto = riga.partition(":")
        sezione = self._sezioni.get(nome.strip().lower())
        return (sezione, resto.strip()) if sezione and (due_punti or not resto) else (None, "")

    def _nome_dell_esame(self, riga: str) -> bool:
        """«TC ADDOME SENZA MDC»: un tipo di esame seguito solo da parti del corpo e modalità di esecuzione."""
        parole = re.findall(r"[^\W\d_]+(?:\.[^\W\d_]+)*", riga.lower())
        return bool(parole) and parole[0] in self._esami and all(p in self._distretti for p in parole[1:])

    def _in_fondo(self, riga: str) -> dict[str, str]:
        """I dati di una riga nel corpo del referto, solo se ogni valore ha la forma giusta: altrimenti è una frase."""
        trovati = self._etichette.trova(riga)
        for campo, valore in trovati.items():
            if campo == "paziente" and {"codice_fiscale", "data_nascita"} & trovati.keys():
                continue
            giusto = {"autore": _MEDICO.fullmatch, "codice_fiscale": e_un_codice}.get(campo, leggi_data)
            if campo not in _FUORI_TESTA or not giusto(valore):
                return {}
        return trovati

    def _firmatario(self, riga: str, paragrafo: list[str], dopo_la_firma: bool) -> str | None:
        """Il nome del medico, «» se la riga è solo «Il medico radiologo», None se non è una firma.
        Il nome alla fine di una frase andata a capo («discusso con il / Dott. Rossi») non è una firma."""
        firma = self._firma.fullmatch(riga) if riga[0].isupper() else None
        if firma and (not firma["resto"] or _MEDICO.fullmatch(firma["resto"])):
            return firma["resto"]
        finita = not paragrafo or paragrafo[-1].endswith((".", "!", "?"))
        return riga if _MEDICO.fullmatch(riga) and (dopo_la_firma or finita) else None

    def _dividi(self, testo: str) -> list[tuple[int, int]]:
        """Posizioni delle frasi. Il punto non chiude la frase dopo un'abbreviazione («dx.», «v.n.», «N.B.»)
        né prima di una parola minuscola («cfr. esame prec. del 12/03»)."""
        confini, inizio = [], 0
        for m in re.finditer(r"[.!?](?=\s|$)", testo):
            ultima = re.search(r"\S+$", testo[: m.end()])[0].lower().lstrip("(«\"'")
            seguito = testo[m.end() :].lstrip()
            abbreviata = ultima in self._abbreviazioni or re.fullmatch(r"(?:[^\W\d_]\.){2,}", ultima)
            if seguito and (abbreviata or (m[0] == "." and seguito[0].islower())):
                continue
            confini.append((inizio, m.end()))
            inizio = m.end()
        confini.append((inizio, len(testo)))
        frasi = []
        for a, b in confini:
            pezzo = testo[a:b]
            a += len(pezzo) - len(pezzo.lstrip())
            b -= len(pezzo) - len(pezzo.rstrip())
            if b > a:
                frasi.append((a, b))
        return frasi

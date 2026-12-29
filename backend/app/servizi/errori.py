"""Errori applicativi: l'API li traduce in codici HTTP (DP 6.4)."""


class NonTrovato(Exception):
    """404"""


class Conflitto(Exception):
    """409: operazione non ammessa nello stato corrente."""

    def __init__(self, messaggio: str, **dettagli):
        super().__init__(messaggio)
        self.dettagli = dettagli


class NonValido(Exception):
    """422: dati della richiesta non validi."""


class ServizioEsterno(Exception):
    """503: il servizio IA non risponde o risponde male."""


class TroppiTentativi(Exception):
    def __init__(self, secondi: int):
        super().__init__(f"troppi tentativi sbagliati: riprovare tra {secondi} secondi")
        self.secondi = secondi

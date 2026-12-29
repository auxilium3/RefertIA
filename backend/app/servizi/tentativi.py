"""Attesa dopo troppi accessi sbagliati con lo stesso nome utente (RF-AUT-06).

Il conteggio sta in memoria: il backend è un solo processo e un riavvio lo azzera. L'attesa è breve per
non dare a chi sbaglia apposta il modo di tenere fuori un medico."""

from __future__ import annotations

import threading
from collections import defaultdict, deque
from math import ceil
from time import monotonic

TENTATIVI = 5
ATTESA_SECONDI = 60
_MASSIMO_NOMI = 10_000
# Le prove sullo stesso nome si fanno una alla volta: a raffica, tutte insieme, supererebbero il limite prima
# che la prima risulti sbagliata.
_turni = [threading.Lock() for _ in range(64)]

_blocco = threading.Lock()
_sbagliati: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=TENTATIVI))


def turno(username: str) -> threading.Lock:
    return _turni[hash(username) % len(_turni)]


def attesa(username: str) -> int:
    """Secondi da aspettare prima di riprovare; 0 se si può provare subito."""
    with _blocco:
        ultimi = _sbagliati.get(username)
        if not ultimi or len(ultimi) < TENTATIVI:
            return 0
        restano = ATTESA_SECONDI - (monotonic() - ultimi[-1])
        if restano <= 0:
            del _sbagliati[username]
            return 0
        return ceil(restano)


def segna_errore(username: str) -> None:
    with _blocco:
        if len(_sbagliati) >= _MASSIMO_NOMI:
            _sbagliati.clear()  # nomi inventati a raffica: meglio ripartire che riempire la memoria
        _sbagliati[username].append(monotonic())


def azzera(username: str) -> None:
    with _blocco:
        _sbagliati.pop(username, None)

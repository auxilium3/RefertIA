# RefertIA

Sintesi verificabile dei referti clinici con IA. Progetto del gruppo 70 per il corso di
Ingegneria del Software e Fondamenti Web, A.A. 2026/2027.

Leonardo Carlucci, Giuseppe Lovecchio, Mariagrazia Cofone, Alessandro Dipasquale

RefertIA legge i referti di laboratorio e di imaging di un paziente e ne compone una sintesi. Ogni riga
riporta alla frase o alla riga del referto da cui proviene. Controlli automatici indipendenti dall'IA
segnalano i dati dubbi, e il medico li rivede uno per uno prima di confermare.

> Prototipo didattico, non destinato all'uso clinico. Pazienti, medici, laboratori e referti
> sono inventati; le soglie delle regole sono dimostrative.

## Avvio

Serve solo [Docker Desktop](https://www.docker.com/products/docker-desktop/), acceso. Dalla cartella
del progetto, in PowerShell:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

(su macOS e Linux il primo comando è `cp .env.example .env`)

La prima volta servono alcuni minuti. Quando i messaggi si fermano, aprire **https://localhost:8443**.
Il certificato è autofirmato, quindi il browser avvisa: scegliere «Avanzate» e poi «Procedi».

| Account | Ruolo | Che cosa vede |
|---|---|---|
| `medico.reparto` | medico | pazienti (anche per aggiungerli), sintesi, revisione |
| `responsabile.laboratorio` | responsabile clinico | regole di gravità, registro, indicatori |
| `amministratore` | amministratore | account e anagrafica dei pazienti |

La password dei tre account è `refertia-demo` (variabile `PASSWORD_DEMO` nel file `.env`).

### Prova in due minuti

1. Entrare come `medico.reparto` e aprire **Rossi Mario**.
2. Il fascicolo vuoto si apre sui **Referti**: importare gli 8 file di `dati-test/referti/paziente-01`.
3. Scheda **Sintesi**: fare clic su una riga per vedere la fonte evidenziata. **Andamenti** mostra i valori nel tempo.
4. **Inizia la revisione**. Le risposte registrate contengono due errori inseriti apposta: una negazione
   invertita nella RX torace e un reperto dimenticato nella TC del 15/11.
5. Rispondere alle 14 domande, controllare il riepilogo, confermare e copiare la sintesi.

### Comandi utili

| Scopo | Comando |
|---|---|
| Fermare | `Ctrl+C`, oppure `docker compose down` |
| Ripartire | `docker compose up` |
| Ripartire dopo avere cambiato il codice | `docker compose up --build` |
| Passare a una versione nuova del progetto | sostituire i file tenendo il proprio `.env`, poi `docker compose up --build`: i dati restano |
| Cancellare tutti i dati e ricominciare | `docker compose down -v` |
| Vedere i messaggi del backend | `docker compose logs backend` |

### Se qualcosa non va

- **«docker» non è riconosciuto, o «cannot connect to the Docker daemon»**: aprire Docker Desktop e
  aspettare che risulti avviato, poi aprire un nuovo PowerShell.
- **Docker Desktop chiede WSL**: eseguire `wsl --install` in PowerShell come amministratore e riavviare.
- **«port is already allocated»**: un altro programma usa la porta 8443 o 8080. Aggiungere al file `.env`,
  per esempio, `PORTA_HTTPS=9443` e `PORTA_HTTP=9080`, e aprire https://localhost:9443.
- **«Troppi tentativi»**: dopo 5 password sbagliate l'account aspetta un minuto. Se la password è stata dimenticata,
  l'amministratore ne imposta una nuova dalla pagina **Account**.
- **«password authentication failed»** dopo avere cambiato le password in `.env`: il database conserva
  quelle vecchie. `docker compose down -v` lo ricrea, cancellando i dati.

## Servizio IA

Si sceglie nel file `.env`, senza cambiare il codice. Dopo la modifica: `docker compose up -d`.

| `IA_ADATTATORE` | Che cosa fa | Che cosa serve |
|---|---|---|
| `registrato` (predefinito) | legge le risposte salvate in `servizio-ia/registrate`; funziona solo con i referti di `dati-test` | niente, nemmeno Internet |
| `groq` | interroga un modello ospitato da [Groq](https://console.groq.com), con piano gratuito limitato | `GROQ_API_KEY` |
| `api` | interroga il modello indicato in `IA_MODELLO` | `ANTHROPIC_API_KEY` |
| `locale` | interroga un modello eseguito con [Ollama](https://ollama.com) | Ollama acceso e il modello di `IA_LOCALE_MODELLO` |

Con `groq`, dopo avere scritto la chiave in `.env`:

```powershell
docker compose up -d
docker compose exec backend python /app/strumenti/prova_ia.py
```

La prova manda al modello un referto inventato di quattro frasi e dice se tutto funziona. Il modello si cambia con
`GROQ_MODELLO`: `openai/gpt-oss-120b` (predefinito) oppure `qwen/qwen3.8-27b`. I limiti gratuiti sono sulla [pagina di Groq](https://console.groq.com/docs/rate-limits): se si raggiunge quello al minuto il
sistema aspetta, se si raggiunge quello giornaliero il referto va in errore e si può rielaborare il giorno
dopo. Le frasi lasciano il computer: usare **solo referti inventati**.

La chiave API sta solo nel file `.env`, che Git ignora. Le risposte registrate sono costruite dalle
annotazioni e **non** da un modello: servono per i test e per la demo.

## Test

I test girano a ogni pull request (`.github/workflows/ci.yml`). Per eseguirli sul proprio computer
servono anche [Python 3.13](https://www.python.org/downloads/) e [Node.js 22](https://nodejs.org).

```powershell
# backend. Serve un database di prova
docker run -d --name refertia-test -p 5433:5432 -e POSTGRES_USER=refertia_owner -e POSTGRES_PASSWORD=owner -e POSTGRES_DB=refertia postgres:17-alpine
cd backend
pip install -r requirements-dev.txt
python -m pytest

# interfaccia
cd ../frontend
npm ci
npm test

# prove complete nel browser, con il sistema avviato e il database vuoto
npx playwright install chromium firefox
npx playwright test --project chrome
```

Misure per la validazione, con il sistema avviato:

| Che cosa misura | Comando |
|---|---|
| quota di errori segnalati dai controlli automatici | `docker compose exec backend python /app/strumenti/valuta_controlli.py` |
| accuratezza del modello configurato (con `groq`, `api` o `locale`) | `docker compose exec backend python /app/strumenti/valuta_modello.py` |
| tempi di elaborazione e di risposta | `cd frontend`, poi `npm ci` e `npm run tempi` |

## Cartelle

| Cartella | Contenuto |
|---|---|
| `backend/app/dominio/` | la logica clinica: lettura, controlli, regole, sintesi, coda. Non usa database né IA |
| `backend/app/servizi/` | i casi d'uso: import, elaborazione, revisione, regole, account, audit |
| `backend/app/adattatori/` | servizio IA (quattro varianti) e archivio dei file |
| `backend/app/persistenza/`, `backend/migrazioni/` | tabelle, vincoli e permessi del database |
| `backend/app/api/` | endpoint HTTP |
| `frontend/src/` | interfaccia React |
| `config/` | regole, espressioni di negazione e incertezza, lessico, parametri, formati riconosciuti |
| `servizio-ia/` | prompt e risposte registrate |
| `dati-test/` | referti sintetici, annotazioni e file da cui sono generati |
| `strumenti/` | generazione dei dati di prova e misure |
| `docs/` | documentazione |

## Documentazione

- [Guida al codice](docs/guida-al-codice.md): come funziona e dove si trova ogni parte
- [Manuale del medico](docs/manuale-medico.md) e [del responsabile clinico](docs/manuale-responsabile.md)
- [Decisioni di progetto](docs/decisioni.md), con differenze dai documenti già consegnati e limiti noti
- [Tracciabilità](docs/tracciabilita.md): per ogni requisito, il test che lo verifica
- [Regole di annotazione](docs/annotazione.md) dei referti di prova

## Dati di prova

Si modificano solo i file in `dati-test/sorgenti/` e in `config/`. Poi:

```powershell
pip install -r strumenti/requirements.txt -r backend/requirements.txt
python strumenti/genera_dati.py
python strumenti/valida_dati.py
python strumenti/genera_registrate.py
```

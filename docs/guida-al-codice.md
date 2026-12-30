# Guida al codice

Descrive la struttura del codice e il percorso dei dati, per chi deve modificare o estendere il progetto.
I codici tra parentesi sono i requisiti della specifica (SR).

## L'idea in tre frasi

L'IA legge soltanto i testi liberi e per ogni reperto deve citare le parole esatte del referto. Il codice,
senza usare l'IA, ricontrolla ogni risposta e compone la sintesi con frasi a modello fisso. Ciò
che non torna finisce in una coda, e la sintesi vale solo quando il medico ha deciso su ogni elemento.

## Come sono divisi i pezzi

```
browser ──HTTPS──> nginx (frontend) ──> FastAPI (backend) ──> PostgreSQL (db)
                                              │
                                              └──> servizio IA: Groq, API, Ollama o risposte registrate
```

Nel backend ogni livello conosce solo quelli sotto di sé:

| Livello | Cartella | Compito |
|---|---|---|
| API | `api/` | riceve la richiesta, controlla il ruolo, chiama un servizio, risponde in JSON |
| Servizi | `servizi/` | casi d'uso e transazioni |
| Dominio | `dominio/` | tutta la logica clinica, in funzioni pure: si prova senza database e senza IA (RNF-MAN-03) |
| Persistenza | `persistenza/` | tabelle (SQLAlchemy) |
| Adattatori | `adattatori/` | servizio IA e file su disco |

## Il percorso di un referto

0. **Paziente** (`servizi/pazienti.py`). Medico o amministratore ne registrano i dati; il codice fiscale è unico
   (RF-PAZ-01). `servizi/anagrafica.py` li modifica, elimina e ripristina (RF-PAZ-02, RF-PAZ-03).
1. **Import** (`servizi/importazione.py`). Si controllano formato e duplicati, si salva il file e se ne
   registra l'impronta SHA-256. L'API risponde subito; l'elaborazione prosegue in background (RF-IMP-05).
2. **Lettura** (`servizi/elaborazione.py`). Ogni referto ha la sua transazione, quindi un errore non
   blocca gli altri (RNF-AFF-02).
   - *Laboratorio*: `dominio/laboratorio.py` legge CSV, FHIR e PDF con i modelli di
     `config/modelli-lettura`. L'IA non è coinvolta.
   - *Imaging*: `dominio/lettura.py` separa intestazione, sezioni e frasi. `dominio/pseudonimi.py`
     sostituisce con X nome, codice fiscale, data di nascita, telefoni, email e nomi dei medici. L'IA riceve solo le
     frasi numerate.
   - *Identità*: `dominio/identita.py` confronta il referto con l'anagrafica; `dominio/doppioni.py` trova i referti
     ripetuti (RF-IMP-07).
   - *Dati del referto*: `dominio/etichette.py` riconosce le righe «Etichetta: valore» e le date; `dominio/lettura.py`
     le cerca anche in fondo al referto, insieme alla firma (RF-IMP-08).
3. **Controlli** su ogni dato:

   | Codice | Dove | Che cosa controlla |
   |---|---|---|
   | L1-L5 | `dominio/gravita.py` | colonne, codice e unità, plausibilità, intervallo del laboratorio, indicatore alto/basso |
   | V1 | `dominio/verifiche.py` | la citazione esiste davvero in quella frase |
   | V2 | `dominio/verifiche.py`, `confronti.py` | entità, sede, lato, misure, data e controllo consigliato sono nella frase; l'esame precedente è nel fascicolo |
   | V3 | `dominio/analizzatore.py` | presente/assente, certo/incerto e confronto coincidono con quelli ricalcolati dalle regole |
   | Copertura | `dominio/copertura.py` | ogni frase ha prodotto un dato, oppure è segnalata |

4. **Sintesi** (`servizi/composizione.py`, `dominio/composizione.py`). Sul fascicolo completo si applicano
   le regole di gravità e si scrivono le righe, sempre con lo stesso modello e senza IA (RF-SIN-01).
5. **Coda** (`dominio/coda.py`). Sette classi, dalla più urgente: valori critici, controlli falliti,
   conclusioni non coperte, novità, incertezze, follow-up, altre frasi non coperte.
   Togliere un referto (RF-IMP-06) ripete i passi 4 e 5 senza i suoi dati; il file resta nell'archivio.
6. **Revisione** (`servizi/revisione.py`). Una decisione per elemento. Una correzione crea un dato nuovo e
   conserva quello originale. La conferma è possibile solo a coda finita. Se la sintesi viene
   ricomposta, ogni domanda riporta la decisione precedente (RF-REV-10).
7. **Versione discorsiva** (`servizi/discorsiva.py`, `dominio/discorsiva.py`), facoltativa. L'IA riceve le righe
   della sintesi, non i referti. I controlli S1-S7 confrontano ogni frase con i dati che cita; ciò che non torna, o
   che il modello ha dimenticato, è sostituito dalla riga della sintesi.

## I quattro pattern

| Pattern | Dove | Perché |
|---|---|---|
| Adapter | `adattatori/servizio_ia.py`: `ServizioIA` e quattro sottoclassi | si cambia fornitore dell'IA con una variabile (RNF-MAN-01) |
| Strategy | `dominio/laboratorio.py`: un modo di leggere per formato | un formato nuovo non tocca gli altri |
| State | `dominio/stati.py`: una classe per ogni stato della sintesi | le transizioni non previste sono rifiutate in un solo punto |
| Repository | `servizi/composizione.py`: `Fascicolo` | carica in una volta tutti i dati di un paziente |

## Stati della sintesi

In elaborazione → Da verificare → In verifica → Verificata. Da «Da verificare» e «In verifica» si può
scartare. Un nuovo import rende Obsoleta la sintesi in ogni stato, tranne se è già stata scartata.

## Sicurezza

- Password con bcrypt; token firmato che scade dopo 30 minuti (`servizi/utenti.py`). Un cambio di password annulla i
  token precedenti.
- Dopo 5 password sbagliate si aspetta un minuto (`servizi/tentativi.py`). Le prove sullo stesso nome si fanno una
  alla volta, così una raffica di richieste non supera il limite.
- Ruolo controllato sul server in ogni endpoint (`api/dipendenze.py`), non solo nell'interfaccia.
- Registro di audit in sola aggiunta: un trigger vieta modifica e cancellazione, e il backend usa un
  utente del database che non può disattivarlo (`migrazioni/versions/0002_integrita_e_permessi.py`).
- L'impronta del referto si ricalcola a ogni apertura: un file alterato esce dalla sintesi (RF-IMP-04).
- Due conferme simultanee: `SELECT ... FOR UPDATE` le mette in fila, la seconda riceve l'errore 409.
- Il browser non conserva le risposte con i dati dei pazienti (`Cache-Control: no-store`).

## Interfaccia

`src/api.ts` fa le richieste, `src/sessione.tsx` conserva l'utente collegato. Una pagina per percorso in
`src/pagine/`: `Pazienti.tsx` (elenco), `Paziente.tsx` (sintesi, referti, andamenti, follow-up), `Revisione.tsx`
(una domanda per volta e riepilogo), `Regole.tsx`, `Registro.tsx`, `Account.tsx`, `Anagrafica.tsx` (pazienti visti dall'amministratore).
`componenti/Andamenti.tsx` mostra i riquadri dei parametri e il grafico, `componenti/Scadenza.tsx` avvisa prima che
la sessione finisca, `componenti/Riparo.tsx` mostra un messaggio se una pagina va in errore. `domande.ts` trasforma un elemento della coda in una domanda semplice; `componenti/Percorso.tsx` calcola i tre passi e il prossimo da fare; `componenti/Fonte.tsx` mostra il referto con la frase evidenziata.

## Domande frequenti sulle scelte di progetto

**Perché non usare l'IA per tutto?** Perché può inventare o invertire una negazione con lo stesso tono con
cui dice una cosa giusta. Qui l'IA propone soltanto, e un secondo metodo indipendente la controlla.

**Che cosa succede se l'IA scrive «presente» per «non si apprezzano lesioni»?** V3 trova l'espressione
«non si apprezzano», ricalcola «assente», segnala la discordanza e mostra le due letture affiancate. Il
fascicolo dimostrativo contiene un errore di questo tipo.

**E se dimentica un reperto?** La frase risulta non coperta ed entra in coda.

**Chi decide che un valore è critico?** Una regola con soglie numeriche, versione e approvazione del
responsabile clinico. Mai l'IA (RF-GRA-02).

**E se un referto è di un'altra persona?** Con un codice fiscale diverso non viene letto. Se il codice manca ma il
nome o la data di nascita non corrispondono, lo chiede al medico nella revisione.

**Che cosa succede se il server si spegne mentre legge i referti?** Al riavvio riprende quelli rimasti a metà.

**Che cosa succede se l'IA non risponde?** I referti di laboratorio si leggono lo stesso; quelli di imaging
risultano in errore, entrano in coda e si possono rielaborare.

**Dove cambio le espressioni di negazione?** In `config/contesto/it.yaml`; poi `docker compose restart backend`.

## Esplorare l'API

Con il sistema avviato, `docker compose exec backend python -c "import json, app.main as m; print(json.dumps(m.app.openapi()))"`
stampa la descrizione OpenAPI di tutti gli endpoint.

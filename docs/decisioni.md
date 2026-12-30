# Decisioni di progetto

Le decisioni D1-D8 sono nella Sezione 5.3 del documento di progetto (DP). Qui sono elencate le
modifiche decise durante lo sviluppo, riassunte nella Sezione 5.15 della relazione finale.
SR = specifica dei requisiti; UML = documento dei diagrammi.

| N. | Modifica | Motivo | Documenti toccati |
|---|---|---|---|
| M1 | Il modello linguistico restituisce numero di frase e citazione; inizio e fine li calcola l'adattatore, cercando la citazione dentro la frase indicata. V1 resta: se la citazione non c'è, fallisce. | Un modello linguistico non conta i caratteri in modo affidabile. RF-EST-02 resta soddisfatto, perché la posizione arriva dall'adattatore, che fa parte di «Servizio IA (adattatore)» nel diagramma di sequenza. | DP 6.6 e Listato 6.1 |
| M2 | `ValoreLaboratorio` ha l'attributo facoltativo `operatore` (`<` oppure `>`). | Un risultato come «< 0,5» non è rappresentabile con il solo numero. FHIR ha lo stesso campo (`Quantity.comparator`). | DP Tabella 6.1, UML Figura 3.1 |
| M3 | La coda si apre con `POST /sintesi/{id}/coda/apertura`; `GET /sintesi/{id}/coda` la legge soltanto. | Una GET non deve cambiare lo stato del server. | DP Tabella 6.2, UML messaggi 21-23 |
| M4 | Nuovi endpoint: elenco dei pazienti, follow-up, sintesi discorsiva, indicatori, elenco degli account. | Richiesti da UML 2.3, RF-CON-05, RF-SIN-07, RF-AUD-04, RF-AUT-04. | DP Tabella 6.2 |
| M5 | Diagrammi degli stati e delle attività aggiornati allo SR. | Una sintesi diventa Obsoleta anche se non verificata (RF-SIN-06) e si può scartare anche da Da verificare; in coda non entrano le negazioni in quanto tali (SR 4.1). | DP Figure 5.4 e 5.6 |
| M6 | Il deployment ha tre contenitori permanenti (frontend, backend, db) e tre volumi (database, archivio dei referti, certificato). | Il DP contava un volume come quarto contenitore. | DP 5.5 |
| M7 | `Referto` ha l'attributo `esame` (per esempio «TC addome»). | La riga della sintesi mostra il nome dell'esame (DP 6.10), ma `tipo` distingue solo laboratorio e imaging. | DP Tabella 6.1, UML Figura 3.1 |
| M8 | Le righe «Etichetta: valore» in testa al referto (paziente, codice fiscale, data...) sono lette come metadati e non diventano frasi (per il resto del referto, M18 e P26). Una riga non riconosciuta è trattata come frase. | I dati identificativi dell'intestazione non arrivano al servizio IA (RNF-PRI-03) e la copertura misura solo il contenuto clinico. | DP 6.6 |
| M9 | Nuovo requisito RF-PAZ-01: il medico e l'amministratore registrano un paziente (nome, cognome, codice fiscale, data di nascita). Endpoint `GET` e `POST /anagrafica`. L'amministratore vede solo questi dati, mai referti e sintesi; ogni registrazione è nel registro di audit. | La SR dava i pazienti per esistenti e il sistema si poteva usare solo con quelli di prova. L'amministratore continua a non accedere ai dati clinici (SR 2.1). | SR 2.1 e 4.1, DP Tabella 6.2, UML casi d'uso e classe Amministratore |
| M10 | Nuovo requisito RF-IMP-06: il medico toglie dal fascicolo un referto caricato per errore, indicando il motivo, e può ripristinarlo. La sintesi corrente diventa Obsoleta e se ne compone una nuova. Attributi `Referto.escluso_il` e `motivo_esclusione`; endpoint `POST /pazienti/{id}/referti/{id}/esclusione` e `/ripristino`. | Mancava un modo per rimediare a un file sbagliato. Il file non viene cancellato, quindi RNF-SEC-05 resta valido, e l'azione è nel registro di audit. | SR 4.1, DP Tabelle 6.1 e 6.2, UML Figura 3.1 |
| M11 | La revisione mostra un elemento per volta, con il punto del referto già evidenziato accanto al dato, e un riepilogo finale prima della conferma. In una discordanza le due letture sono le due risposte possibili. | La schermata a tre colonne risultava confusa. L'ordine resta quello delle sette classi (RF-REV-02) e ogni decisione riguarda un solo elemento (RF-REV-05). | DP, prototipo della coda di revisione |
| M12 | Nuovo requisito RF-IMP-07: il sistema confronta nome, codice fiscale e data di nascita scritti nel referto con l'anagrafica e controlla che la data dell'esame sia possibile. Segnala anche i doppioni (stesso contenuto in due file) e lo stesso file già importato per un altro paziente, senza dire quale. | Con il solo codice fiscale (P8), un referto che non lo riportava entrava nel fascicolo di chiunque senza avvisi. | SR 4.1 |
| M13 | Nuovi requisiti RF-AUT-05 e RF-AUT-06: ognuno cambia la propria password e l'amministratore ne imposta una nuova a chi l'ha dimenticata; dopo 5 password sbagliate l'account aspetta un minuto. Un avviso permette di prolungare la sessione prima che scada. Endpoint `POST /auth/password`, `POST /auth/rinnovo`, `POST /utenti/{id}/password`; attributo `Utente.password_cambiata_il`. | Una password dimenticata non aveva rimedio e i tentativi di accesso erano illimitati. | SR 4.1, DP Tabelle 6.1 e 6.2 |
| M14 | Nuovo requisito RF-GRA-09: prima di approvare una regola il responsabile vede quanti valori già presenti cambierebbero. Una soglia fuori dai valori plausibili del parametro è rifiutata. Endpoint `GET /regole/{id}/impatto`. | Con 62 al posto di 6,2 il potassio non sarebbe mai risultato critico. L'anteprima mostra solo conteggi, perché il responsabile non apre i fascicoli. | SR 4.1, DP Tabella 6.2 |
| M15 | Nuovo requisito RF-REV-10: quando una sintesi viene ricomposta, ogni domanda mostra la decisione presa la volta precedente sullo stesso dato. La decisione va comunque ripetuta. | Un referto in più obbligava a rifare la revisione senza ricordare nulla. Riportare le decisioni da sole violerebbe RF-REV-05. | SR 4.1 |
| M16 | Nuovo requisito RF-SIN-09: la sintesi si stampa o si salva in PDF dal browser, con il suo stato in evidenza. | Una copia su carta deve dire se è stata verificata. | SR 4.1 |
| M17 | I follow-up mostrano la data prevista, calcolata dall'intervallo scritto dal radiologo, e se nel fascicolo c'è un esame successivo dello stesso tipo. L'elenco dei pazienti mostra quanti valori critici ha ciascuno. | È il dato che serve per primo. È un conto sul calendario: il sistema non dice se il controllo è stato fatto. | RF-CON-05, DP Tabella 6.2 |
| M18 | Nuovo requisito RF-IMP-08: data, medico, firma e codice fiscale si cercano in tutto il referto, anche in fondo e su righe con più dati. Se manca la data dell'esame si usa quella della firma, con un avviso in coda; se non c'è nessuna data la scrive il medico e il referto viene letto di nuovo. Endpoint `POST /pazienti/{id}/referti/{id}/data-esame`, azione `DATA_REFERTO` nel registro. | Molti referti hanno data e firma in fondo: prima non venivano letti. Il sistema non sceglie una data in silenzio, e una data scritta nel file non si può cambiare. | SR 4.1, DP 6.6 e Tabella 6.2 |
| M19 | Nuovi requisiti RF-PAZ-02 e RF-PAZ-03: il medico e l'amministratore correggono i dati di un paziente, oppure lo eliminano indicando il motivo. Alla modifica ogni referto si riconfronta con i nuovi dati: quelli bloccati da un errore di battitura si leggono, e una modifica che smentisce un referto già letto è rifiutata. Un paziente eliminato esce dagli elenchi e non si apre più, ma si può ripristinare. Attributi `Paziente.eliminato_il` e `motivo_eliminazione`; endpoint `PATCH /anagrafica/{id}`, `POST /anagrafica/{id}/eliminazione` e `/ripristino`, `GET /anagrafica/eliminati`. | Un errore nei dati non aveva rimedio. I file originali non si cancellano mai (RNF-SEC-05), quindi l'eliminazione riguarda gli elenchi; ogni azione è nel registro. | SR 4.1, DP Tabelle 6.1 e 6.2, UML Figura 3.1 |

## Precisazioni introdotte scrivendo il codice

Punti che i documenti lasciavano aperti. Non cambiano nessun requisito.

| N. | Scelta | Motivo |
|---|---|---|
| P1 | V2 controlla, oltre all'entità, anche che la sede e la data dell'esame di confronto siano scritte nella frase. Controlla inoltre le misure, il lato (destro o sinistro), le parole aggiunte al nome del reperto e il controllo consigliato. | Una sede, una misura o un lato sbagliato altrimenti passerebbe inosservato. |
| P2 | L'esame di confronto deve avere la stessa data e lo stesso tipo (TC, RX, ecografia, RM) nominato nella frase. | RF-VER-03 chiede «dello stesso tipo e della stessa data». |
| P3 | Un dato che non supera V1, V2 (entità, sede o data), L2 o L3 entra nella sintesi solo dopo una decisione del medico. Se manca soltanto l'esame di confronto, il reperto si vede comunque, con la segnalazione. | Il dato con fonte dubbia non deve sembrare affidabile. |
| P4 | Un dato con più motivi compare una sola volta in coda, nella classe più urgente. | La decisione riguarda il dato, non il motivo. |
| P5 | «Non pertinente» esclude il dato dalla sintesi. Finché la sintesi è In verifica il medico può cambiare una decisione. | RF-REV-04 non dice che cosa succede dopo. |
| P6 | Regole, confronti e copertura si calcolano dopo la lettura di tutti i referti, sul fascicolo completo. | La misura o l'esame precedente possono arrivare nello stesso import. |
| P7 | Una frase con una raccomandazione ma senza follow-up estratto è coperta solo in parte. | È l'omissione più rischiosa. |
| P8 | Un referto con un codice fiscale diverso da quello del paziente non viene interpretato. Un file già presente nel fascicolo è rifiutato. Gli altri dubbi sull'identità sono segnalati in coda (M12). | Evitano dati di un'altra persona e valori doppi. |
| P9 | Un risultato come «< 5» con intervallo 3-10 non supera L5, perché non si può stabilire se è nell'intervallo. | Il sistema non deve indovinare. |
| P10 | `POST /pazienti/{id}/elaborazione` ripete l'elaborazione dopo un errore o dopo uno scarto. | Il DP prevede il nuovo tentativo (Figura 5.4) ma nessun endpoint. |
| P11 | Se un referto risulta alterato dopo la verifica, la sintesi diventa Obsoleta e se ne compone una nuova senza quel referto. | Applica insieme RF-IMP-04 e RF-SIN-06. |
| P12 | I valori numerici sono decimali esatti e non `double`. | «1,0» deve restare «1,0» e i confronti con le soglie devono essere esatti. |
| P13 | Attributi aggiunti: `Referto.nome_file`, `laboratorio`, `dettaglio_stato`, `importato_il`; `Frase.dettaglio_copertura`; `ElementoRevisione.ordine`, `dato_medico`; `FraseSintesi.ordine`, `controlli_falliti`. | Servono per mostrare nome, origine, motivo e ordine. |
| P14 | Un quarto contenitore, `migrazioni`, prepara il database e termina. Il backend usa un utente che non è proprietario delle tabelle. | Con le credenziali dell'applicazione non si può modificare il registro di audit (RNF-SEC-06). |
| P15 | Gli adattatori del servizio IA stanno in `backend/app/adattatori`; `servizio-ia/` contiene i prompt e le risposte registrate. | Prompt e risposte si cambiano senza toccare il codice (RNF-MAN-02). |
| P16 | «Fonte aperta» nel registro (RF-AUD-01) indica che il medico ha aperto il referto completo. La frase o la riga di origine è sempre visibile. | RF-REV-03 chiede dato e fonte nella stessa schermata: se contasse la sola frase, l'indicatore sarebbe sempre positivo. |
| P17 | Le risposte si attivano 0,4 secondi dopo la comparsa di una domanda. | Un doppio clic non deve decidere anche l'elemento seguente. |
| P18 | Un quarto adattatore, `groq`, usa il piano gratuito di Groq con un modello open-weight (`openai/gpt-oss-120b`). Invia una richiesta alla volta e rispetta le attese indicate dal servizio. Il sito mostra quale modello ha letto i referti e scritto la versione discorsiva. | Il gruppo non ha una chiave a pagamento. L'interfaccia `ServizioIA` non cambia (RNF-MAN-01). I limiti gratuiti rallentano l'elaborazione: RNF-PRE-01 non è soddisfatto con questo piano (mediana 157,5 s, `docs/misure/`). |
| P19 | La versione discorsiva è un testo continuo con rimandi numerati alle fonti. Può omettere i dati normali, ripetuti o superati: il sito dice quanti dati cita sul totale. S2 controlla anche che ogni valore segua il nome del proprio esame e che «alto» o «basso» corrispondano al dato. | Con il primo prompt il modello scriveva un elenco. Riunendo più valori nella stessa frase, due numeri scambiati sarebbero passati inosservati. |
| P20 | Una variazione rilevante si calcola rispetto a tutte le misure comprese nei giorni della regola, non solo rispetto all'ultima. La riga della sintesi riporta il valore e la data di confronto. | Un'emoglobina che scende poco alla volta (da 14 a 8,3 in più prelievi) non sarebbe mai segnalata. |
| P21 | Nella versione discorsiva un controllo in più, S7, scarta le frasi con terapie, cause o giudizi rassicuranti che non sono nei dati. Se il modello non riporta un valore critico o un follow-up, il sistema aggiunge la riga della sintesi. | I controlli S1-S6 guardano ciò che è scritto, non ciò che manca o che viene aggiunto. |
| P22 | Prima dell'invio al servizio IA si mascherano, dentro le frasi, anche email, numeri di telefono, altri codici fiscali e nomi dei medici. | Potrebbero comparire nel testo libero (RNF-PRI-03). |
| P23 | Una frase che l'IA dichiara «non clinica» è segnalata comunque, se non è nella sezione Tecnica e non contiene un'espressione prevista in `config/contesto/it.yaml`. | Altrimenti «non clinica» nasconderebbe un reperto grave. |
| P24 | Una correzione del medico passa gli stessi controlli di plausibilità e di unità dei dati letti. | 590 mmol/L al posto di 5,90 verrebbe accettato come dato verificato. |
| P25 | Un file rovinato, protetto da password o scritto male è «non interpretato», con il motivo. Se il database non risponde, il sito lo dice e si riprende da solo. | RNF-AFF-02: nessun referto deve bloccare gli altri o mostrare un errore incomprensibile. |
| P26 | Il quesito («Quesito clinico: ...»), la riga della firma e le righe ripetute identiche su ogni pagina restano visibili nel referto, ma non diventano frasi e non vanno al servizio IA. | Il quesito è un sospetto, non un risultato. Le altre righe producevano domande inutili nella revisione. |
| P27 | Il lessico distingue il quadro generale dai dettagli («diverticolosi» non è «diverticolo») e comprende termini di conclusione come «flogosi». Il prompt chiede all'IA di riportarli come reperti a sé. | In un referto di prova l'IA aveva tralasciato «flogosi acuta» e nessun controllo lo segnalava. |
| P28 | Per la sede, V2 accetta una parola declinata in modo diverso («rene destro» per «reni [...] di destra»). Lato, sigle e numeri devono coincidere. | Produceva domande inutili su dati giusti. Gli errori inseriti che i controlli riconoscono restano 1016 su 1029. |
| P29 | Quando una decisione su un dato copre tutta la frase, la domanda ancora aperta sulla stessa frase esce dalla coda; ricompare se il medico cambia idea. | La coda contiene solo gli elementi previsti dalla SR 4.1: una frase coperta non ne fa più parte. |

## Altre differenze rispetto ai documenti iniziali

- La macchina di riferimento (VIN-07) non è più il PC fisso ma un Lenovo ThinkPad T14 Gen 2 (Intel Core
  i5-1145G7, 16 GB di RAM).
- La SR citava LOINC 2.83 e il DP 2.82: la versione di riferimento è la 2.83.
- L'analisi dei costi prevedeva l'API di Anthropic. Le prove usano il piano gratuito di Groq con
  `openai/gpt-oss-120b`; il modello si cambia nel file `.env`.
- Con `groq` le frasi, già senza dati identificativi, vanno a un servizio negli Stati Uniti: si usano solo
  referti inventati (RNF-PRI-01).

## Limiti noti

- Su 1029 errori inseriti uno alla volta nel set annotato (`strumenti/valuta_controlli.py`) i controlli ne
  segnalano 1016 (98,7%), senza falsi allarmi su 107 reperti e 109 frasi. I 13 che sfuggono sono una sede non
  riportata dal servizio IA (9) e un reperto dimenticato quando la stessa frase ne contiene un altro (4). Frasi e
  liste di espressioni sono state scritte insieme: su referti nuovi la percentuale può essere più bassa.
- Accuratezza di `openai/gpt-oss-120b` (29/12/2026, una sola esecuzione, `docs/misure/`): sui 13 referti annotati, 109
  frasi, trova 104 reperti su 107 (97,2%) e 104 dei 108 restituiti sono giusti (96,3%). Presente o assente è giusto in
  tutti i 104, la certezza in 100, il confronto in 103. La sede coincide in 85 (81,7%): spesso il modello la scrive dentro
  il reperto invece che nel suo campo. Lo strumento conta 34 differenze e 12 stanno in frasi segnalate, compresi tutti gli
  errori su certezza, confronto e follow-up; le altre 22 riguardano la sede (17) o come i reperti sono divisi (5). I
  referti sono pochi e scritti dal gruppo: su referti veri il risultato può essere diverso.
- Tempi sul ThinkPad T14 Gen 2 (29/12/2026, `docs/misure/`): ognuna delle cinque operazioni di RNF-PRE-02, ripetuta 20
  volte, resta sotto 1 s; la misura più lunga è 478 ms.
- RNF-PRE-01 non è soddisfatto con il piano gratuito di Groq: le 5 elaborazioni da 20 referti (29/12/2026, ThinkPad) hanno
  richiesto tra 152,6 e 204,4 s, mediana 157,5 s, contro un limite di 120 s. Nessun referto in errore. Il codice impiega
  2,8 s: il resto è attesa del servizio, che ammette 8.000 token al minuto.
- Lo studio di usabilità con 6 partecipanti (RNF-USA-01, priorità S) non è stato svolto.
- Le risposte in `servizio-ia/registrate/` sono costruite dalle annotazioni, non prodotte da un modello.
  L'accuratezza del modello si misura con `strumenti/valuta_modello.py` e una chiave (anche quella gratuita di Groq).
- I controlli S1-S7 sulla sintesi discorsiva sono lessicali: una parafrasi scorretta può sfuggire.
- Il certificato HTTPS è autofirmato: il browser mostra un avviso.
- Il dizionario comprende 13 parametri di laboratorio. Gli altri si leggono e si mostrano, ma restano senza codice
  LOINC e quindi fuori dalle regole. Un valore in un'unità diversa da quella della regola (per esempio potassio in
  mEq/L) non è convertito: è segnalato al medico.
- Le date si leggono in forma numerica con l'anno di quattro cifre (02/12/2026, 2026-12-02) o con il mese in lettere.
  Una data scritta in un altro modo va inserita a mano.
- Il lessico clinico è una lista: un termine che non contiene, se l'IA lo tralascia in una frase già in parte estratta,
  può non essere segnalato. Si amplia in `config/lessico/it.yaml` senza toccare il codice.
- La stessa persona può proporre e approvare una regola: la SR non chiede due responsabili.
- L'attesa dopo gli accessi sbagliati è in memoria: si azzera se il backend si riavvia.
- Mancano l'integrazione con sistemi ospedalieri e la lettura dei referti scansionati. Anche il testo scritto dentro
  un'immagine (per esempio nome e data sopra una TC) non viene letto.

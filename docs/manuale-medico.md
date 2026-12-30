# Manuale del medico

RefertIA è un prototipo didattico: usare solo referti inventati.

## Entrare

Aprire https://localhost:8443 e accedere. La sessione dura 30 minuti: poco prima della fine un avviso permette
di continuare. Con un clic sul proprio nome, in alto, si cambia la password. Dopo 5 password sbagliate l'accesso
aspetta un minuto. Chi ha dimenticato la password ne chiede una nuova all'amministratore.

## Trovare o aggiungere un paziente

La pagina **Pazienti** elenca i pazienti con i valori critici, le domande ancora aperte e il prossimo passo da fare. Si cercano per nome o codice fiscale e
si filtrano per gruppo: da rivedere, senza referti, verificati.

**Nuovo paziente** chiede cognome, nome, data di nascita e codice fiscale. **Genera un codice di prova** scrive
un codice inventato. Nei referti deve comparire lo stesso codice fiscale, altrimenti non vengono letti. Dopo il
salvataggio si apre il fascicolo, pronto per l'import.

Nel fascicolo, **Modifica dati** corregge nome, data di nascita e codice fiscale. RefertIA riconfronta i referti con i
nuovi dati: se uno già letto dice altro, la modifica è rifiutata e il messaggio indica quale. **Elimina** toglie il
paziente dall'elenco, con il motivo; in fondo alla pagina **Pazienti**, sotto **Pazienti eliminati**, si può
ripristinare con referti e sintesi.

## Il fascicolo

In alto ci sono i tre passi (importa, rivedi, conferma) e il pulsante per quello da fare adesso. Le linguette
aprono sintesi, referti, andamenti e follow-up.

## Importare i referti

1. Aprire il paziente e scegliere la scheda **Referti**. Un fascicolo vuoto si apre già lì.
2. Selezionare i file, anche più insieme, o trascinarli nel riquadro. Formati: PDF con testo, TXT, CSV, FHIR
   Observation (JSON). I PDF ottenuti da una scansione non si possono leggere.
3. L'elaborazione parte da sola. Un file rifiutato è elencato con il motivo; gli altri proseguono.

RefertIA controlla che nome, codice fiscale e data di nascita scritti nel referto siano quelli del paziente. Un
codice fiscale diverso blocca la lettura; gli altri dubbi, e i referti che sembrano doppioni, diventano domande
della revisione.

Se nel referto non è scritta la data dell'esame, RefertIA usa quella della firma e lo segnala nella revisione. Se non
c'è nessuna data, accanto al referto compare **Scrivi la data**: dopo averla scritta il referto viene letto.

Importare nuovi referti rende **Obsoleta** la sintesi precedente e ne crea una nuova, da rivedere.

## Leggere la sintesi

La barra in cima porta a ogni sezione. Accanto ai valori di laboratorio un segno mostra dove cade il risultato
rispetto all'intervallo di riferimento (il tratto verde). Le righe sono in ordine di importanza, dai valori critici ai follow-up. Con un clic su una riga si apre a
fianco il referto con la frase, o la riga della tabella, evidenziata.

Ogni reperto mostra sempre due etichette: *presente* o *assente*, e *certo*, *probabile* o *possibile*.

Nel testo di un referto l'aspetto di ogni frase indica che cosa è stato letto:

| Aspetto | Significato |
|---|---|
| testo normale | la frase ha prodotto almeno un dato |
| tratteggio arancione | manca una parte: un termine, una misura o un follow-up |
| testo grigio | tecnica dell'esame o dati amministrativi |
| linea rossa | nessun dato: leggere la frase |

**Stampa**, in alto a destra nella sintesi, la stampa o la salva in PDF. Finché non è confermata, il foglio riporta
«sintesi non verificata».

La **versione discorsiva**, facoltativa, racconta la sintesi in un testo continuo scritto dall'IA. Ogni frase rimanda
alla fonte con un numero; le frasi che non superano i controlli sono sostituite dalla riga della sintesi.

## Togliere un referto sbagliato

Nella scheda **Referti**, premere **Togli** accanto al referto e scegliere il motivo. I suoi dati escono dalla
sintesi, che viene ricomposta e va rivista di nuovo. Il file non viene cancellato: si trova sotto **Referti
tolti**, da cui si può **ripristinare**.

## Rivedere e confermare

**Inizia la revisione** apre una domanda per volta, dalla più urgente. A sinistra c'è la frase del referto con il
punto evidenziato, a destra ciò che RefertIA ha capito, sotto le risposte.

| Risposta | Quando usarla |
|---|---|
| Sì, confermo | il dato è giusto |
| No, correggo | il dato è sbagliato: si scrive quello giusto e l'originale resta conservato |
| Sì, aggiungo | una frase contiene un reperto che manca |
| Non serve | il dato esce dalla sintesi |

Quando l'IA e il controllo automatico hanno letto la frase in modo diverso, le due letture sono le due risposte:
si sceglie quella che corrisponde al referto. **Vedi tutto il referto** apre il documento intero. Una domanda si può
saltare e riprendere più tardi. Se lo stesso dato era già stato rivisto in una sintesi precedente, sotto la
domanda compare la decisione di allora: è un promemoria, la risposta va data di nuovo.

Alla fine il **Riepilogo** elenca tutte le risposte, che si possono ancora cambiare. **Conferma la sintesi** si attiva
quando non manca nessuna decisione. Solo dopo compare **Copia nel diario clinico**. Se la sintesi non è
utilizzabile, **Scarta la sintesi** chiede un motivo.

## Altre schede

- **Andamenti**: un riquadro per ogni parametro, dai critici ai normali, con l'ultimo valore e la differenza dalla
  misura precedente. Un clic apre il grafico con l'intervallo di riferimento.
- **Follow-up**: i controlli raccomandati nei referti, con la frase di origine e la data prevista. «Data passata»
  significa solo che il giorno è trascorso: RefertIA non sa se il controllo è stato fatto altrove.

## Segnalazioni

| Messaggio | Che cosa fare |
|---|---|
| Referto non interpretato: manca la data | premere **Scrivi la data** nella scheda Referti |
| Referto non interpretato, altri motivi | il formato non è previsto: leggere l'originale |
| Errore di elaborazione | premere **Rielabora i referti**, in alto nel fascicolo |
| Il nome nel referto non corrisponde all'anagrafica | aprire il referto: se è di un'altra persona, toglierlo |
| Può essere un doppione | aprire i due referti: se sono uguali, toglierne uno |
| Referto alterato | il file non è più quello importato: importarlo di nuovo dalla fonte |

La sintesi non sostituisce i referti. Le soglie sono dimostrative.

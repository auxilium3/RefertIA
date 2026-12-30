# Manuale del responsabile clinico

## Regole di gravità

La pagina **Regole di gravità** elenca le regole con versione, condizione, fonte e stato. Solo una regola
approvata si applica, e solo una regola può rendere critico un valore.

**Proporre una regola**

1. **Proponi una regola**, oppure **Nuova versione** accanto a una regola esistente.
2. Scegliere parametro, unità e livello:
   - *critico*: soglia minima, massima o entrambe;
   - *variazione rilevante*: differenza da una misura dei giorni precedenti, in percentuale o nella stessa unità,
     entro il numero di giorni indicato.
3. Indicare la fonte clinica della soglia.

Una soglia fuori dai valori possibili per quel parametro è rifiutata: di solito manca la virgola. La proposta non
ha effetto finché non viene approvata.

**Approvare**

**Approva** mostra prima l'effetto della regola: quanti dei valori già presenti diventerebbero critici, o non lo
sarebbero più. Dopo la conferma la regola è in vigore dalla sintesi successiva. Una regola approvata non si modifica più:
si propone una nuova versione. Le sintesi già composte riportano le versioni usate.

Il sistema non converte le unità: un valore in un'unità diversa da quella della regola non è classificato
e finisce in coda per il medico.

## Registro e indicatori

Il registro mostra chi ha fatto che cosa e quando: accessi riusciti e rifiutati, cambi di password, import, decisioni, conferme, scarti, regole,
account. Si filtra per periodo, utente e azione. Nessuno può modificarlo o cancellarlo.

| Indicatore | Come leggerlo |
|---|---|
| Decisioni prese senza aprire il referto completo | se è alta, le conferme potrebbero essere automatiche |
| Durata mediana | pochi secondi per ogni elemento sono un segnale di fretta |
| Correzioni | se è alta, i dati estratti sono poco affidabili |

## Account e pazienti

Li gestisce l'amministratore.

- **Account**: **Nuovo account** chiede nome utente, password iniziale e ruolo. Un account disattivato non può
  accedere, ma le sue azioni restano nel registro. **Nuova password** serve a chi l'ha dimenticata: gli accessi già
  aperti di quell'account vengono chiusi.
- **Pazienti**: **Nuovo paziente** registra i dati anagrafici, **Modifica** li corregge, **Elimina** toglie il paziente dall'elenco (si può ripristinare in fondo alla pagina). L'amministratore non vede referti e sintesi.

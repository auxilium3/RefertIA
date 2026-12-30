# Regole di annotazione dei referti di imaging

Le stesse regole valgono per le annotazioni di riferimento e per il prompt del servizio IA.

1. **Entità**: parole presenti nella frase, copiate così come sono. Una misura del reperto ne fa
   parte: «Nodulo di 6 mm».
2. **Più reperti nella stessa frase** si annotano separati: «Colecisti distesa, priva di calcoli»
   contiene «Colecisti distesa» (presente) e «calcoli» (assente).
3. **Descrizioni di normalità** sono reperti presenti: «Reni in sede».
4. **Certezza**: *probabile* per «compatibile con», «riferibile a», «come da»; *possibile* per
   «sospetto», «dubbio», «non si può escludere». Conta solo ciò che dice la frase stessa.
5. **Confronto** solo se la frase lo dichiara. «Linfonodi aumentati di numero» non è un confronto
   con un esame precedente. La data si annota se è scritta nella frase.
6. **Reperto risolto**: polarità assente e confronto risolto.
7. **Follow-up**: si collega al reperto nominato nella frase. Se la frase nomina solo l'esame
   consigliato, l'entità è l'esame: «rivalutazione ecografica».
8. **Frasi non cliniche**: solo tecnica d'esame o dati amministrativi, mai nelle Conclusioni.

## Limite del set di prova

Liste di espressioni e frasi sono state scritte insieme, quindi il set mostra che i controlli
funzionano nei casi previsti, non quanto sono accurati su referti mai visti. Per misurarlo serve un
gruppo di referti separato, scritto da chi non ha guardato le liste in `config/contesto/`.

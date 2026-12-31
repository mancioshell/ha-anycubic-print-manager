# Anycubic Print Manager

Beta per Home Assistant 2026.12 e Kobra S1. Una configurazione, un sensore, una prenotazione e un archivio separati per stampante. [Scheda per la dashboard](https://github.com/mancioshell/anycubic-print-manager-card).

## Installazione con Marketplace (HACS)

Da **Impostazioni → Marketplace**, collega GitHub e aggiungi `mancioshell/ha-anycubic-print-manager` come repository personalizzato. Apri **Anycubic Print Manager**, abilita se necessario le versioni beta e scarica la versione con tag. Riavvia Home Assistant se richiesto. Aggiungi l’integrazione da **Impostazioni → Dispositivi e servizi** e scegli il dispositivo di Anycubic Cloud.

Scegli un solo metodo di installazione. Le istruzioni per la copia manuale servono a chi installa dai sorgenti.

## Prova in un ambiente separato

1. Installa e configura [Anycubic Cloud di ljschmitt](https://github.com/ljschmitt/hass-anycubic_cloud_v3). La beta accetta per l’invio le versioni 0.5.7-beta.2 e 0.5.7-beta.5. L’account resta in Anycubic Cloud.
2. Copia `custom_components/anycubic_print_manager` nella directory `custom_components` dell’istanza di prova. Riavvia e apri **Impostazioni → Dispositivi e servizi → Aggiungi integrazione**. Seleziona Anycubic Print Manager e la Kobra S1 già registrata.
3. Seleziona ugello e alimentazione del filamento. Puoi scegliere ACE principale, bobina esterna o automatico. Se la stampante normalmente è spenta, indica esplicitamente l’ACE se presente. La presa dedicata, il misuratore, gli allarmi, la videocamera e le notifiche sono facoltativi. Evita altri gestori o automazioni di stampa sulla stessa macchina.
4. Per asciugare il filamento imposta su Anycubic Cloud un preset verificato. Il gestore cerca la temperatura scelta e la durata sufficiente per preparazione, stampa e 60 minuti di margine. Per PLA e PLA+ propone 45 °C, per PETG, ABS e ASA l’asciugatura è disabilitata fino alla configurazione. Il timer continua in stampa senza proroghe automatiche.
5. Accedi come amministratore. Aggiungi la scheda usando il sensore del gestore. Carica un G-code monomateriale di Anycubic Slicer Next, massimo 100 MiB. L’archivio privato rimane nel volume sotto `<config>/anycubic_print_manager/<entry_id>/`. Fai un backup prima di rimuovere o ricreare la configurazione.

## Prima di confermare

Controlla il file nello slicer, piatto libero e pulito, ugello, bobina, quantità di filamento, ventilazione e sorveglianza. L’ingombro mostra il contorno, senza verificare le istruzioni della macchina. Il caricamento temporaneo su Anycubic avviene solo prima dell’invio.

**Subito** avvia la preparazione. **Accendi alle** imposta l’accensione della presa. **Stampa dalle** anticipa la preparazione di cinque minuti più la durata dell’asciugatura. L’orario è quello di Home Assistant e la stampa può partire più tardi.

Le prenotazioni future sopravvivono ai riavvii. Se la preparazione è iniziata o la finestra è scaduta, controlla direttamente stampante, presa e asciugatura. Non viene ripetuto l’ordine. Puoi annullare una prenotazione solo prima della preparazione. Lo spegnimento a freddo è facoltativo e dipende dalle verifiche sul lavoro completato.

Questa versione è stata verificata offline. La prova fisica sorvegliata resta da eseguire. [Dettagli tecnici in inglese](README.md).

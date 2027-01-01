# Anycubic Print Manager

Beta per Home Assistant 2026.12 e Kobra S1. Configurazione, sensore, coda e archivio separati per stampante. [Scheda per la dashboard](https://github.com/mancioshell/anycubic-print-manager-card).

## Ringraziamenti e videocamera

Grazie a [ljschmitt](https://github.com/ljschmitt) e ai [contributori di Anycubic Cloud](https://github.com/ljschmitt/hass-anycubic_cloud_v3/graphs/contributors) per [l’integrazione Home Assistant](https://github.com/ljschmitt/hass-anycubic_cloud_v3) e [Anycubic Cloud Card](https://github.com/ljschmitt/hass-anycubic_card). Il loro lavoro gestisce account, MQTT, dati e comandi di stampante e ACE, lettura del G-code, caricamento sul Cloud e riproduzione video. Print Manager aggiunge archivio locale, pianificazione, stime dei costi e coda supervisionata. I due repository di Print Manager sono progetti indipendenti.

Premi l’icona della videocamera e scegli **Anycubic Cloud**. La scheda usa il lettore incluso in Anycubic Cloud, senza richiedere la sua scheda separata. Accedi via HTTPS o localhost. Il lettore originale apre la sessione con il fornitore video. Chiudendo la finestra, nascondendo la pagina o scegliendo la videocamera esterna il lettore si disconnette. Print Manager non salva credenziali video. La disponibilità dipende da modello, firmware, rete e versione del lettore.

Puoi selezionare un’entità `camera.*` nelle opzioni dell’integrazione o nel campo `external_camera` della scheda, che ha la precedenza. **Videocamera esterna** apre il riquadro di Home Assistant. Con `hide_cloud_camera: true` puoi nascondere la sorgente Cloud. La scheda non seleziona altre videocamere in automatico.

## Pianificazione e attività nella 0.2.0-beta.1

Aggiorna entrambi i componenti Print Manager per usare tutte le funzioni. La demo simula i dati e tiene disattivato il video.

- **Fine prevista** calcola a ritroso la preparazione usando durata della stampa, asciugatura e cinque minuti per la connessione. L’anteprima mostra orari indicativi.
- **Tieni in coda** salva fino a 25 piani per stampante, ordinati per inizio della preparazione. Solo una prenotazione alla volta può partire. In **Attività**, dopo aver liberato il piatto, rivedi il piano, aggiorna gli orari scaduti e conferma. Lo storico conserva gli ultimi 100 esiti, compresi annullamenti e interruzioni. Anche il riuso delle impostazioni richiede una nuova conferma.
- Nelle opzioni dell’integrazione imposta i minuti di preasciugatura per materiale. Con zero il profilo resta disattivato. Per ogni stampa puoi applicare il profilo. Il gestore seleziona il preset ACE più breve alla temperatura indicata che copre preasciugatura, stampa e 60 minuti di margine. L’umidità è informativa.
- Imposta prezzo al kg, prezzo al kWh e potenza media in watt nell’integrazione o in **Opzioni di stampa**. Zero indica un dato mancante. Il calcolo usa i grammi dello slicer e la potenza media durante preasciugatura e stampa. Il totale richiede entrambe le voci. A fine stampa, se il misuratore in W ha fornito dati continui, lo storico stima l’energia dai campioni dell’intero ciclo gestito, compreso l’eventuale raffreddamento monitorato. Il filamento resta una stima.
- Preparazione, attività di stampa rilevata, completamento ed errori aggiornano la notifica persistente e l’eventuale entità di notifica. Per ulteriori automazioni puoi usare l’evento `anycubic_print_manager_job`.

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

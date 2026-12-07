# MediStock - Gestione magazzino ambulatorio

App per **Windows (.exe)** e **Android (.apk)** per gestire farmaci e materiali di un ambulatorio.

## Funzioni
- Articoli: nome, categoria, lotto, quantità, scorta minima, scadenza (gg/mm/aaaa), ubicazione, note
- **Carico / scarico** con motivo e operatore; storico movimenti (Windows) e giacenza mai negativa
- Dashboard: scaduti, in scadenza entro 30/60 giorni, sotto scorta minima (evidenziati a colori)
- **Calendario scadenze** (telefono e PC): giorni colorati per scaduto / entro 30 giorni / oltre, con elenco dei materiali del giorno; selettore data con scorciatoie (+6 mesi, +1 anno, +2, +3, fine mese) nell'inserimento
- **In uso (telefono):** il pulsante arancione apre la fotocamera; scansioni il prodotto iniziato e, dopo la conferma, viene scaricato 1 pezzo con motivo "In uso" (si parte dalla confezione che scade prima). Il popup mostra la scadenza più prossima di quel prodotto, con lotto, ubicazione e altri lotti; se il codice è un DataMatrix con scadenza e lotto, avvisa quando la confezione che hai in mano scade dopo un'altra, o se la scadenza è già superata. Un codice mai visto si associa una volta a un articolo esistente; senza fotocamera si sceglie dall'elenco. La scheda resta nell'archivio anche a giacenza 0.
- Ricerca per nome, lotto, ubicazione; filtro per categoria
- Esportazione CSV per Excel (Windows)
- Impostazioni: dati ambulatorio, responsabile, destinatari alert, server SMTP, email di prova
- Email di alert giornaliera dal PC (attività pianificata)
- App Android semplificata: inserimento materiale e scadenze, invio al PC

I dati restano **solo sul dispositivo** (SQLite): Windows in `%APPDATA%\MediStock`, Android nello spazio privato dell'app.

### Codici a barre
Ogni articolo può avere uno o più codici (EAN, GTIN, DataMatrix dei farmaci, Code 39). Si associano dal telefono alla prima scansione "In uso" oppure dal PC, nella scheda articolo. La scansione usa Google Code Scanner: serve un telefono con Google Play Services.

## Sincronizzazione telefono -> PC
Il telefono serve per inserire materiale e scadenze; il PC è il "centro" (storico, export, email).
1. Sul PC apri MediStock > Impostazioni > **Sincronizzazione**: vedi *indirizzo* e *codice*.
2. Sul telefono (stesso Wi-Fi) apri Impostazioni, inserisci indirizzo e codice, tocca "Salva e verifica".
3. Finito l'inserimento, in Magazzino tocca **Invia al PC**. Il PC riceve nuovi articoli e movimenti e restituisce l'elenco aggiornato.

L'invio è sicuro da ripetere (nessun doppio conteggio). Le email di alert partono solo dal PC. Se elimini un articolo sul PC sparisce dal telefono al prossimo invio; l'eliminazione fatta sul telefono non viene propagata al PC.

## Icona
`assets/icon.svg` è il sorgente (scatola con croce, sfondo verde acqua chiaro); da lì sono generati `icon.png` (Android) e `icon.ico` (Windows: EXE, finestra, barra delle applicazioni).

## Struttura
```
medistock/     core condiviso (db, alert, email, export)
ui_windows/    interfaccia CustomTkinter
ui_android/    interfaccia Kivy
main.py        ingresso unico (Android/Windows; --alert = invia solo l'email)
buildozer.spec configurazione APK
tests/         test del core
```

## Scaricare EXE e APK (GitHub Actions)
- **Actions → Build Windows EXE → Run workflow** → scarica `MediStock-Windows` (contiene `MediStock.exe`)
- **Actions → Build Android APK → Run workflow** → scarica `MediStock-Android` (APK debug)
- Creando un tag `v1.1.0` i file vengono allegati anche alla Release.

Per installare l'APK sul telefono: abilita "Installa app sconosciute" per il browser/file manager.

## Build in locale
```
pip install -r requirements-dev.txt
python main.py                      # avvio da codice
pyinstaller --onefile --windowed --name MediStock --collect-all customtkinter main.py
```
Android (Linux/WSL): `pip install buildozer && buildozer android debug` → APK in `bin/`.

## Email di alert
In Impostazioni inserisci destinatari e SMTP (Gmail: `smtp.gmail.com`, porta 587, **password per le app**).
Su Windows esegui `installa_alert_giornaliero.bat` (accanto a `MediStock.exe`) per l'invio ogni giorno alle 07:00.
Il telefono non invia email: gestisce tutto il PC.

## Note di sicurezza
La password SMTP è salvata in chiaro nel database locale: usa un account/password per le app dedicati agli alert.
La sincronizzazione avviene in rete locale con un codice di abbinamento, senza cloud; il traffico non è cifrato (HTTP), quindi usa un Wi-Fi fidato.

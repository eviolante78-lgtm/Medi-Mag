
# MediStock - Gestione Magazzino Ambulatorio Medico
v1.0.0 - Windows EXE + Android APK

## Struttura
/medistock
  database.py -> SQLite, tabelle items + settings
  email_alerts.py -> controllo scadenze <60gg, <30gg, scaduti + scorta minima
  windows/main_windows.py -> UI Windows con CustomTkinter, unico pulsante Impostazioni in sidebar
  android/main_android.py -> UI Kivy per APK
  medistock.db -> database locale (auto-creato)

## Funzioni implementate
- Farmaci e materiali con: nome, categoria, lotto, quantità, scorta minima, scadenza
- Dashboard con KPI
- Magazzino con ricerca e filtro categoria
- Alert per scadenza e scorta minima
- Impostazioni (UNICO PULSANTE):
  - Nome, Indirizzo, Telefono, Mail ambulatorio
  - Nominativo addetto gestione
  - Mail multiple alert (lista aggiungi/rimuovi)
  - SMTP config per invio reale
  - Versione programma
  - Test invio email

## Windows - Crea EXE
pip install -r requirements.txt
pip install pyinstaller
pyinstaller --onefile --windowed --name MediStock windows/main_windows.py

## Android - Crea APK
cd android
buildozer android debug
# APK in bin/

## Email automatiche
Il file email_alerts.py può essere schedulato con Task Scheduler Windows o cron Android per invio giornaliero.
Configura SMTP nelle Impostazioni (es. Gmail: smtp.gmail.com, 587).

## Nota
Il progetto è pronto, non carica immagini esterne.

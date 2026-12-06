@echo off
REM Crea un'attivita' pianificata che invia ogni giorno alle 07:00 l'email di alert.
REM Esegui questo file dalla stessa cartella in cui si trova MediStock.exe.
set EXE=%~dp0MediStock.exe
schtasks /create /tn "MediStock Alert" /tr "\"%EXE%\" --alert" /sc daily /st 07:00 /f
if errorlevel 1 (echo Errore nella creazione dell'attivita') else (echo Attivita' creata: MediStock Alert, ogni giorno alle 07:00)
pause

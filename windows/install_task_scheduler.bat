@echo off
echo Installazione task giornaliero MediStock ore 07:00
schtasks /create /tn "MediStock Alert" /tr "%~dp0auto_alert.py" /sc daily /st 07:00 /f
echo Task creato! Controlla in Task Scheduler -> MediStock Alert
pause

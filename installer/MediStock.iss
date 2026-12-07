; Installer di MediStock (Inno Setup 6). Compilazione: ISCC /DMyAppVersion=1.2.0 installer\MediStock.iss
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "MediStock"
#define MyAppExe "MediStock.exe"

[Setup]
AppId={{8C1E4B6A-5F0D-4E7B-9A53-3D2A6B7C1F10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=MediStock
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=MediStock-Setup-{#MyAppVersion}
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktopicon"; Description: "Crea un'icona sul desktop"; GroupDescription: "Icone aggiuntive:"
Name: "autostart"; Description: "Avvia MediStock automaticamente all'accensione del PC (consigliato: il telefono si sincronizza solo se il programma è aperto)"; GroupDescription: "Avvio:"; Flags: unchecked

[Files]
Source: "..\dist\MediStock\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\windows_tools\installa_alert_giornaliero.bat"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\MediStock"; Filename: "{app}\{#MyAppExe}"
Name: "{group}\Attiva email di alert giornaliera (ore 07:00)"; Filename: "{app}\installa_alert_giornaliero.bat"
Name: "{group}\Disinstalla MediStock"; Filename: "{uninstallexe}"
Name: "{autodesktop}\MediStock"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon
Name: "{commonstartup}\MediStock"; Filename: "{app}\{#MyAppExe}"; Tasks: autostart

[Run]
; consente al telefono di raggiungere il PC sulla rete locale (porta della sincronizzazione)
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""MediStock sincronizzazione"" dir=in action=allow protocol=TCP localport=8765 profile=private"; Flags: runhidden; StatusMsg: "Configurazione del firewall..."
Filename: "{app}\{#MyAppExe}"; Description: "Avvia MediStock"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""MediStock sincronizzazione"""; Flags: runhidden
; i dati (cartella MediStock in %APPDATA%) NON vengono cancellati alla disinstallazione

; L'installatore per Windows, fatto con Inno Setup 6 (https://jrsoftware.org/isinfo.php). Lo lancia
; costruisci.py, che mette i valori: Versione, Numeri, Diritti, Programma, Icona, Uscita, NomeDelFile.
; Solo lettere semplici in questo file: le frasi della finestra sono quelle di Inno Setup, gia' tradotte.

[Setup]
; Non cambia mai: Windows riconosce cosi' che una versione nuova prende il posto di quella di prima.
AppId={{64E9F4C6-E87D-4B87-BBFC-82FDEFD961C7}
AppName=Tekna Lab
AppVersion={#Versione}
AppVerName=Tekna Lab {#Versione}
AppPublisher=K3IRON
AppPublisherURL=https://www.k3iron.it
AppCopyright={#Diritti}
VersionInfoVersion={#Numeri}
; Solo per chi lo installa: non serve la password dell'amministratore.
PrivilegesRequired=lowest
DefaultDirName={autopf}\Tekna Lab
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#Icona}
UninstallDisplayIcon={app}\TeknaLab.exe
OutputDir={#Uscita}
OutputBaseFilename={#NomeDelFile}
CloseApplications=yes

[Languages]
Name: "italiano"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "scrivania"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; Una versione nuova parte pulita: i file di quella di prima che non servono piu' non restano.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\licenze"

[Files]
Source: "{#Programma}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Tekna Lab"; Filename: "{app}\TeknaLab.exe"
Name: "{autodesktop}\Tekna Lab"; Filename: "{app}\TeknaLab.exe"; Tasks: scrivania

[Registry]
; Tekna Lab compare in "Apri con" dei video, senza prendere il posto del programma che li apre gia'.
Root: HKA; Subkey: "Software\Classes\Applications\TeknaLab.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Tekna Lab"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\TeknaLab.exe\shell\open\command"; ValueType: string; ValueData: """{app}\TeknaLab.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Applications\TeknaLab.exe\SupportedTypes"; ValueType: string; ValueName: ".mp4"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\TeknaLab.exe\SupportedTypes"; ValueType: string; ValueName: ".mov"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\TeknaLab.exe\SupportedTypes"; ValueType: string; ValueName: ".mkv"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\TeknaLab.exe\SupportedTypes"; ValueType: string; ValueName: ".avi"; ValueData: ""

[Run]
Filename: "{app}\TeknaLab.exe"; Description: "{cm:LaunchProgram,Tekna Lab}"; Flags: nowait postinstall skipifsilent

[Setup]
AppId={{8E9D5C31-3D7B-4B7A-9F2C-5E7D2B1A4C90}
AppName=Arcadia
AppVersion=2.1.8
AppPublisher=Angelus
DefaultDirName={localappdata}\Programs\Arcadia
DisableDirPage=no
AlwaysShowDirOnReadyPage=yes
DefaultGroupName=Arcadia
PrivilegesRequired=lowest
OutputDir=c:\Logiciels IA\Arcadia
OutputBaseFilename=Arcadia_Setup_2.1.8
SetupIconFile=c:\Logiciels IA\Arcadia\barre.ico
UninstallDisplayIcon={app}\Arcadia.exe
Compression=lzma2
SolidCompression=yes
CloseApplications=force
CloseApplicationsFilter=Arcadia.exe
; Windows ne doit pas redemarrer Arcadia lui-meme : il la relancerait avec les variables
; PyInstaller de l'ancienne version (erreur python312.dll). C'est [Run] qui la relance.
RestartApplications=no

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[InstallDelete]
; Supprime l'ancien dossier _internal de l'ancienne version si present
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "c:\Logiciels IA\Arcadia\Arcadia.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "c:\Logiciels IA\Arcadia\arcadia.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "c:\Logiciels IA\Arcadia\barre.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Arcadia"; Filename: "{app}\Arcadia.exe"; IconFilename: "{app}\barre.ico"
Name: "{autodesktop}\Arcadia"; Filename: "{app}\Arcadia.exe"; Parameters: "--ouvrir"; IconFilename: "{app}\barre.ico"
Name: "{userstartup}\Arcadia"; Filename: "{app}\Arcadia.exe"; IconFilename: "{app}\barre.ico"

[Run]
; Relance Arcadia sans les variables PyInstaller heritees de l'ancienne version (bouton MAJ),
; sinon elle cherche python312.dll dans le dossier _MEI supprime de l'ancienne Arcadia.
Filename: "{cmd}"; Parameters: "/c set ""_PYI_APPLICATION_HOME_DIR="" & set ""_PYI_ARCHIVE_FILE="" & set ""_PYI_PARENT_PROCESS_LEVEL="" & set ""PYINSTALLER_RESET_ENVIRONMENT=1"" & start """" ""{app}\Arcadia.exe"" --ouvrir"; Flags: nowait runhidden

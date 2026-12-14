; Inno Setup script for Project Nebula.
; Build the app first:  python -m PyInstaller --noconfirm Nebula.spec
; Then build this installer:
;   "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\nebula.iss
; The result is dist\NebulaSetup-1.2.0.exe
;
; The app writes nebula.db and nebula.log next to Nebula.exe, so the
; installer uses a per-user folder. No administrator rights are needed.

#define AppName "Project Nebula"
#define AppVersion "1.2.0"
#define AppExe "Nebula.exe"
#define AppURL "https://github.com/sssant1015-cmyk/project-nebula"

[Setup]
AppId={{8C1F4A52-6E2B-4D77-9A3E-2F5D9B61C4A8}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Anthony
SetupIconFile=..\nebula\ui\assets\nebula.ico
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
DefaultDirName={localappdata}\Programs\Nebula
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=NebulaSetup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
VersionInfoVersion={#AppVersion}.0
VersionInfoCompany=Anthony
VersionInfoDescription={#AppName} setup
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
; The whole PyInstaller folder. Miner programs, databases and logs that a
; test run left in dist\Nebula are not packed.
Source: "..\dist\Nebula\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\Nebula\*"; DestDir: "{app}"; \
    Excludes: "\miners\*,*.db,*.db-shm,*.db-wal,*.log,{#AppExe}"; \
    Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start {#AppName}"; \
    Flags: nowait postinstall skipifsilent

[UninstallDelete]
; The app makes these on first start. Remove them when the app is removed.
Type: files; Name: "{app}\nebula.db"
Type: files; Name: "{app}\nebula.db-shm"
Type: files; Name: "{app}\nebula.db-wal"
Type: files; Name: "{app}\nebula.log"
Type: dirifempty; Name: "{app}"

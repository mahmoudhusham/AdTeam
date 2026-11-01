; Inno Setup script for AdTeam-Setup.exe. Built by scripts/build_installer.py, which passes
; /DAppVersion=... /DSourceDir=<PyInstaller onedir output> /DOutDir=<folder for the installer>.
; Per-user install (no administrator needed), so it installs silently with /VERYSILENT.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6B0C2E51-7A0D-4E2B-9C7A-0AD7EA000001}
AppName=AdTeam
AppVersion={#AppVersion}
AppVerName=AdTeam {#AppVersion}
AppPublisher=AdTeam
DefaultDirName={localappdata}\Programs\AdTeam
DefaultGroupName=AdTeam
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutDir}
OutputBaseFilename=AdTeam-Setup
SetupIconFile={#SourcePath}\adteam.ico
UninstallDisplayIcon={app}\AdTeam.exe
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Put an AdTeam shortcut on the desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\AdTeam"; Filename: "{app}\AdTeam.exe"
Name: "{autodesktop}\AdTeam"; Filename: "{app}\AdTeam.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\AdTeam.exe"; Description: "Open AdTeam now"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
; Campaigns (Documents\AdTeam) and app data (%LOCALAPPDATA%\AdTeam) are kept on purpose.

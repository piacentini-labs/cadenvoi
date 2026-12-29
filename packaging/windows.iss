; Installeur Windows, par utilisateur (aucun droit administrateur). Lancé par release.py.
[Setup]
AppId={{B0B6F6D5-3C1E-4E0A-9C6B-7D1F2A58C9E4}
AppName=Cadenvoi
AppVersion={#Version}
AppPublisher=Piacentini Labs
AppPublisherURL=https://jessy-piacentini.com/
AppSupportURL=https://github.com/piacentini-labs/cadenvoi
AppCopyright=Copyright (C) 2026 Jessy Piacentini
VersionInfoVersion={#Version}
VersionInfoCompany=Piacentini Labs
VersionInfoDescription=Installation de Cadenvoi
LicenseFile=..\LICENSE
DefaultDirName={localappdata}\Programs\Cadenvoi
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#Out}
OutputBaseFilename=Cadenvoi-{#Version}-Windows-installeur
SetupIconFile=..\frontend\static\icons\icon.ico
UninstallDisplayIcon={app}\Cadenvoi.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "bureau"; Description: "Créer un raccourci sur le Bureau"

[Files]
Source: "{#Source}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\Cadenvoi"; Filename: "{app}\Cadenvoi.exe"
Name: "{autodesktop}\Cadenvoi"; Filename: "{app}\Cadenvoi.exe"; Tasks: bureau

[Run]
Filename: "{app}\Cadenvoi.exe"; Description: "Ouvrir Cadenvoi"; Flags: postinstall nowait skipifsilent

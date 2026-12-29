; Installeur Windows, par utilisateur (aucun droit administrateur). Lancé par release.py.
[Setup]
AppId={{8E7F0588-A8C2-4AF1-BE86-58E8699B7436}
AppName=Pli Volant
AppVersion={#Version}
AppPublisher=Piacentini Labs
AppPublisherURL=https://jessy-piacentini.com/
AppSupportURL=https://github.com/piacentini-labs/pli-volant
AppCopyright=Copyright (C) 2026 Jessy Piacentini
VersionInfoVersion={#Version}
VersionInfoCompany=Piacentini Labs
VersionInfoDescription=Installation de Pli Volant
LicenseFile=..\LICENSE
DefaultDirName={localappdata}\Programs\Pli-Volant
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#Out}
OutputBaseFilename=Pli-Volant-{#Version}-Windows-installeur
SetupIconFile=..\frontend\static\icons\icon.ico
UninstallDisplayIcon={app}\Pli-Volant.exe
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
Name: "{autoprograms}\Pli Volant"; Filename: "{app}\Pli-Volant.exe"
Name: "{autodesktop}\Pli Volant"; Filename: "{app}\Pli-Volant.exe"; Tasks: bureau

[Run]
Filename: "{app}\Pli-Volant.exe"; Description: "Ouvrir Pli Volant"; Flags: postinstall nowait skipifsilent

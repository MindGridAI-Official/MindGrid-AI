
#define AppName "MindGrid AI"
#define AppVersion "0.5.0-beta"

[Setup]
AppId={{F6E3F98A-CE5A-44EA-B7E1-204FB4D9E8C9}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\MindGrid AI Worker
DefaultGroupName=MindGrid AI
OutputDir=output
OutputBaseFilename=MindGrid-V5-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
WizardStyle=modern

[Files]
Source: "dist\MindGridAI\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "mindgrid.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\MindGrid AI"; Filename: "{app}\MindGridAI.exe"; IconFilename: "{app}\mindgrid.ico"
Name: "{autodesktop}\MindGrid AI"; Filename: "{app}\MindGridAI.exe"; IconFilename: "{app}\mindgrid.ico"

[Run]
Filename: "{app}\MindGridAI.exe"; Description: "Launch MindGrid AI"; Flags: nowait postinstall skipifsilent

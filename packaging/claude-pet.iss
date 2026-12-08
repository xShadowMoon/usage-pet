; Inno Setup 6 script for Claude Pet Windows One-Click Installer
; Installs per-user into %LOCALAPPDATA%\Programs\ClaudePet (no admin/UAC required)
; so data\, custom skins, and in-app self-updates work identically to the portable ZIP.

#ifndef AppVersion
  #define AppVersion "0.9.9"
#endif

#ifndef OutputBase
  #define OutputBase "claude-pet-win-x64-setup"
#endif

[Setup]
AppId={{8E9A74C2-31D4-4F6B-9B7A-4D8C1E5F0901}
AppName=Usage Pet
AppVersion={#AppVersion}
AppPublisher=xShadowMoon
AppPublisherURL=https://github.com/xShadowMoon/usage-pet
AppSupportURL=https://github.com/xShadowMoon/usage-pet/issues
AppUpdatesURL=https://github.com/xShadowMoon/usage-pet/releases
DefaultDirName={localappdata}\Programs\ClaudePet
DefaultGroupName=Usage Pet
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename={#OutputBase}
SetupIconFile=..\assets\default\app.ico
UninstallDisplayIcon={app}\claude-pet.exe
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=claude-pet.exe,claude-pet-cli.exe

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut / 创建桌面快捷方式"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\claude-pet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Usage Pet"; Filename: "{app}\claude-pet.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\default\app.ico"
Name: "{autodesktop}\Usage Pet"; Filename: "{app}\claude-pet.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\default\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\claude-pet.exe"; Description: "Launch Usage Pet / 立即启动桌宠"; Flags: nowait postinstall skipifsilent

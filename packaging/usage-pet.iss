; Inno Setup 6 script for Usage Pet Windows One-Click Installer
; Installs per-user into %LOCALAPPDATA%\Programs\UsagePet (no admin/UAC required)
; so data\, custom skins, and in-app self-updates work identically to the portable ZIP.

#ifndef AppVersion
  #define AppVersion "1.1.4"
#endif

#ifndef OutputBase
  #define OutputBase "usage-pet-win-x64-setup"
#endif

[Setup]
AppId={{8E9A74C2-31D4-4F6B-9B7A-4D8C1E5F0901}
AppName=Usage Pet
AppVersion={#AppVersion}
AppPublisher=xShadowMoon
AppPublisherURL=https://github.com/xShadowMoon/usage-pet
AppSupportURL=https://github.com/xShadowMoon/usage-pet/issues
AppUpdatesURL=https://github.com/xShadowMoon/usage-pet/releases
DefaultDirName={localappdata}\Programs\UsagePet
DefaultGroupName=Usage Pet
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename={#OutputBase}
SetupIconFile=..\assets\default\app.ico
UninstallDisplayIcon={app}\usage-pet.exe
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter=usage-pet.exe,usage-pet-cli.exe,claude-pet.exe,claude-pet-cli.exe
AppMutex=Local\ClaudePet.SingleInstance

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut / 创建桌面快捷方式"; GroupDescription: "Shortcuts:"

[InstallDelete]
Type: files; Name: "{app}\claude-pet.exe"
Type: files; Name: "{app}\claude-pet-cli.exe"
Type: filesandordirs; Name: "{app}\_internal"

[UninstallDelete]
Type: files; Name: "{userstartup}\claude-pet.vbs"
Type: files; Name: "{app}\wake.vbs"

[Files]
Source: "..\dist\usage-pet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Usage Pet"; Filename: "{app}\usage-pet.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\default\app.ico"
Name: "{autodesktop}\Usage Pet"; Filename: "{app}\usage-pet.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\default\app.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\usage-pet.exe"; Description: "Launch Usage Pet / 立即启动桌宠"; Flags: nowait postinstall skipifsilent

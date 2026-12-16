#define AppName "RTL AI Engine"
#define AppVersion "0.18.0-rc.3"
[Setup]
AppId=io.rtlai.Engine
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\RTL AI Engine
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\RTL-AI-Engine.exe
OutputBaseFilename=RTL-AI-Engine-Setup
Compression=lzma2
SolidCompression=yes

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Icons]
Name: "{group}\RTL AI Engine"; Filename: "{app}\RTL-AI-Engine.exe"
Name: "{userdesktop}\RTL AI Engine"; Filename: "{app}\RTL-AI-Engine.exe"; Tasks: desktopicon

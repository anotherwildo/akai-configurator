; The Windows installer (Inno Setup).
;   iscc /DVersion=0.3.0 packaging\desktop\ouroboros-controllers.iss
; expects dist\Ouroboros Controllers (from PyInstaller)

[Setup]
AppId={{6F3C9E28-81BD-4A57-B9E4-D05A72C31F86}
AppName=Ouroboros Controllers
AppVersion={#Version}
AppVerName=Ouroboros Controllers {#Version}
AppPublisher=William Maitland
AppPublisherURL=https://williammaitland.net/apps.html#ouroboros-controllers
AppSupportURL=https://github.com/anotherwildo/akai-configurator/issues
SourceDir=..\..
OutputDir=dist
OutputBaseFilename=Ouroboros-Controllers-{#Version}-Windows-Setup
DefaultDirName={autopf}\Ouroboros Controllers
DefaultGroupName=Ouroboros Controllers
DisableProgramGroupPage=yes
UninstallDisplayIcon={app}\Ouroboros Controllers.exe
SetupIconFile=build\ouroboros-controllers.ico
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
MinVersion=10.0.17763
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Add a desktop shortcut"; Flags: unchecked

[InstallDelete]
; an update replaces the app's own files, so none are left over from the old version
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "dist\Ouroboros Controllers\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Ouroboros Controllers"; Filename: "{app}\Ouroboros Controllers.exe"
Name: "{autodesktop}\Ouroboros Controllers"; Filename: "{app}\Ouroboros Controllers.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Ouroboros Controllers.exe"; Description: "Open Ouroboros Controllers"; Flags: nowait postinstall skipifsilent

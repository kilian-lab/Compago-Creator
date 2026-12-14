; Inno Setup recipe (Phase 51): Compago-Creator-Setup.exe – install like a browser.
; v0.67.9: the file name has no version, so one link always gets the newest Setup:
; https://github.com/kilian-lab/Compago-Creator/releases/latest/download/Compago-Creator-Setup.exe
; Built by tools/make_setup.py, which passes the version and the folders:
;   ISCC /DAppVersion=0.51.0 /DAppLabel="v0.51.0 Beta" /DSourceDir=... /DOutputDir=... /DIconFile=... installer.iss
; Installs for the current user (no admin rights) into %LOCALAPPDATA%\Programs\Compago,
; adds Start menu + optional desktop shortcut and an entry in Windows "Apps", uninstalls cleanly.
; The user's data in %APPDATA%\Compago is never touched – updates keep it, uninstalling keeps it.

#define AppName "Compago Creator"
; Phase 55: shown name "Compago Creator"; the folder stays "Compago" so an update replaces the old install

[Setup]
; fixed id: a newer Setup recognises an installed Compago and updates it in place
AppId={{8E6B5F2A-4C1D-4E7B-9A3F-2D0C6B1E7A51}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppLabel}
AppPublisher=Compago
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Compago
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir={#OutputDir}
OutputBaseFilename=Compago-Creator-Setup
SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\Compago.exe
UninstallDisplayName={#AppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; an update replaces the whole program folder, so files of an older version do not linger
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
; shortcuts of versions before the name "Compago Creator"
Type: files; Name: "{autoprograms}\Compago.lnk"
Type: files; Name: "{autodesktop}\Compago.lnk"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\Compago.exe"; AppUserModelID: "Compago.Compago"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Compago.exe"; Tasks: desktopicon; AppUserModelID: "Compago.Compago"

[Run]
Filename: "{app}\Compago.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
// The Windows autostart entry (Einstellungen -> Allgemein) is removed with the program, but only
// when it points at THIS installation: a Compago started from source keeps its own entry.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Value: String;
begin
  if CurUninstallStep = usUninstall then
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Compago', Value) then
      if Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Value)) > 0 then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'Compago');
end;

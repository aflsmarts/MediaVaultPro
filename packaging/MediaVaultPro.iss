; Inno Setup 6 script for MediaVault Pro. Built by packaging\build.ps1:
;   iscc /DAppVersion=1.0.0 packaging\MediaVaultPro.iss
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{8E0C3C47-5B8A-4C1E-9D2B-6F1A2B3C4D5E}
AppName=MediaVault Pro
AppVersion={#AppVersion}
AppVerName=MediaVault Pro {#AppVersion}
AppPublisher=MediaVault Pro
DefaultDirName={autopf}\MediaVault Pro
DefaultGroupName=MediaVault Pro
DisableProgramGroupPage=yes
; Installs per user without admin rights; the dialog offers "all users".
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\dist
OutputBaseFilename=MediaVaultPro-{#AppVersion}-setup-win64
SetupIconFile=..\mediavault\app.ico
UninstallDisplayIcon={app}\MediaVaultPro.exe
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
ChangesEnvironment=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "addtopath"; Description: "Add MediaVaultPro to PATH (use it from any command prompt)"; GroupDescription: "Command line:"; Flags: unchecked

[Files]
Source: "..\dist\MediaVaultPro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\MediaVault Pro"; Filename: "{app}\MediaVaultPro.exe"
Name: "{group}\MediaVault Pro command prompt"; Filename: "{cmd}"; Parameters: "/k ""set PATH={app};%PATH% && cd /d %USERPROFILE% && MediaVaultPro --help"""
Name: "{group}\Video drag-and-drop tools"; Filename: "{app}\Video Tools"
Name: "{group}\Music drag-and-drop tools"; Filename: "{app}\Music Tools"
Name: "{group}\Read me"; Filename: "{app}\README.md"
Name: "{group}\Uninstall MediaVault Pro"; Filename: "{uninstallexe}"
Name: "{autodesktop}\MediaVault Pro"; Filename: "{app}\MediaVaultPro.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MediaVaultPro.exe"; Description: "Launch MediaVault Pro"; Flags: nowait postinstall skipifsilent

[Code]
const EnvKey = 'Environment';

procedure AddToPath(Dir: string);
var Path: string;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then Path := '';
  if Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Path) + ';') > 0 then exit;
  if (Path <> '') and (Path[Length(Path)] <> ';') then Path := Path + ';';
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path + Dir);
end;

procedure RemoveFromPath(Dir: string);
var Path: string; P: Integer;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Path) then exit;
  Path := ';' + Path + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(Path));
  if P = 0 then exit;
  Delete(Path, P, Length(Dir) + 1);
  Path := Copy(Path, 2, Length(Path) - 2);
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', Path);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if (CurStep = ssPostInstall) and WizardIsTaskSelected('addtopath') then
    AddToPath(ExpandConstant('{app}'));
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    RemoveFromPath(ExpandConstant('{app}'));
end;

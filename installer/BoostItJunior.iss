; Inno Setup script for the Boost It Junior SEO Audit Tool.
; Packages the PyInstaller folder build (dist\Boost It Junior\) into one Setup.exe.
;
; Build:
;   1. pyinstaller "Boost It Junior.spec" --clean -y
;   2. "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" installer\BoostItJunior.iss
;   -> installer\Output\Boost-It-Junior-Setup.exe
;
; Keep AppId unchanged between releases so new versions upgrade in place.

#define MyAppName "Boost It Junior SEO Audit Tool"
; Must match __version__ in boost_it/__init__.py (shown in the app header and footer).
#define MyAppVersion "2.5.2"
#define MyAppPublisher "Boost It Junior"
#define MyAppURL "https://boostitjunior.in"
#define MyAppExeName "Boost It Junior.exe"
#define BuildDir "..\dist\Boost It Junior"

[Setup]
AppId={{5B89E386-AF05-4780-9951-0A6DE97DC15F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}/contact/
DefaultDirName={autopf}\Boost It Junior
DefaultGroupName=Boost It Junior
DisableProgramGroupPage=yes
; Per-user install by default (no admin prompt); the user can still choose all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=Output
OutputBaseFilename=Boost-It-Junior-Setup
SetupIconFile=..\icons\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
VersionInfoVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} Setup
VersionInfoProductName={#MyAppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Boost It Junior"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,Boost It Junior}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Boost It Junior"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,Boost It Junior}"; Flags: nowait postinstall skipifsilent

; Audits, settings and logs live in %LOCALAPPDATA%\BoostItJunior and are left in place on uninstall.

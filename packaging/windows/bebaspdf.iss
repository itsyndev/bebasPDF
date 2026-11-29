; Skrip Inno Setup (gratis: https://jrsoftware.org/isinfo.php) untuk installer Windows.
; Bahasa installer: Inggris (paket bahasa Indonesia tidak resmi disertakan Inno Setup).
; Kompilasi: iscc packaging\windows\bebaspdf.iss   (jalankan setelah pyinstaller)
#define AppName "BebasPDF"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{285B5727-E031-4F9D-A5FE-8E08CD09F670}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=BebasPDF
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=..\..\release
OutputBaseFilename=BebasPDF-{#AppVersion}-windows-setup
SetupIconFile=..\..\bebaspdf\resources\icon.ico
UninstallDisplayIcon={app}\BebasPDF.exe
Compression=lzma2/max
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog
LicenseFile=..\..\LICENSE
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "assocpdf"; Description: "Buka file PDF dengan BebasPDF"; GroupDescription: "Asosiasi file:"; Flags: unchecked

[Files]
Source: "..\..\dist\BebasPDF\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\BebasPDF.exe"
Name: "{group}\Hapus {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\BebasPDF.exe"; Tasks: desktopicon

[Registry]
Root: HKA; Subkey: "Software\Classes\BebasPDF.pdf"; ValueType: string; ValueData: "Dokumen PDF"; Flags: uninsdeletekey; Tasks: assocpdf
Root: HKA; Subkey: "Software\Classes\BebasPDF.pdf\DefaultIcon"; ValueType: string; ValueData: "{app}\BebasPDF.exe,0"; Tasks: assocpdf
Root: HKA; Subkey: "Software\Classes\BebasPDF.pdf\shell\open\command"; ValueType: string; ValueData: """{app}\BebasPDF.exe"" ""%1"""; Tasks: assocpdf
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "BebasPDF.pdf"; ValueData: ""; Flags: uninsdeletevalue; Tasks: assocpdf

[Run]
Filename: "{app}\BebasPDF.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

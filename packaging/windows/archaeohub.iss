; Instalación por usuario. No ejecuta aplicaciones ni cierra procesos de la sesión.
#ifndef PayloadDir
  #error PayloadDir debe indicar una distribución preparada.
#endif
#ifndef PackageOutputDir
  #define PackageOutputDir "..\..\dist"
#endif
#ifndef PackageVersion
  #define PackageVersion "0.7.1"
#endif
#ifndef PackageName
  #define PackageName "ArchaeoHub-" + PackageVersion + "-Inno-Setup-x64"
#endif
#if !FileExists(PayloadDir + "\ArchaeoHub.exe")
  #error Falta ArchaeoHub.exe en PayloadDir.
#endif
#if !FileExists(PayloadDir + "\ArchaeoWorkspace.exe")
  #error Falta ArchaeoWorkspace.exe en PayloadDir.
#endif
#if !FileExists(PayloadDir + "\THIRD_PARTY.md")
  #error Falta THIRD_PARTY.md en PayloadDir.
#endif
#if !FileExists(PayloadDir + "\INSTALLATION_NOTICES.txt")
  #error Falta INSTALLATION_NOTICES.txt en PayloadDir.
#endif

[Setup]
AppId={{2EF9EAC5-8708-454B-B6CF-BB0188639B63}
AppName=ArchaeoHub
AppVersion={#PackageVersion}
AppVerName=ArchaeoHub {#PackageVersion}
AppPublisher=ADOCR
AppComments=Gestión local de proyectos y flujos de trabajo arqueológicos
DefaultDirName={localappdata}\Programs\ArchaeoHub-Desktop
DefaultGroupName=ArchaeoHub
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0.22000
OutputDir={#PackageOutputDir}
OutputBaseFilename={#PackageName}
Compression=lzma2/fast
SolidCompression=yes
LZMANumBlockThreads=1
SetupLogging=yes
WizardStyle=modern
UninstallDisplayIcon={app}\ArchaeoHub.exe
UninstallDisplayName=ArchaeoHub {#PackageVersion}
CloseApplications=no
RestartApplications=no
RestartIfNeededByRun=no
AllowCancelDuringInstall=yes
ChangesEnvironment=no
UsePreviousAppDir=yes
VersionInfoVersion={#PackageVersion}.0
LicenseFile={#PayloadDir}\INSTALLATION_NOTICES.txt

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\ArchaeoHub"; Filename: "{app}\ArchaeoHub.exe"; WorkingDir: "{app}"
Name: "{group}\ArchaeoHub - Ficha avanzada"; Filename: "{app}\ArchaeoWorkspace.exe"; WorkingDir: "{app}"
Name: "{group}\Desinstalar ArchaeoHub"; Filename: "{uninstallexe}"
Name: "{autodesktop}\ArchaeoHub"; Filename: "{app}\ArchaeoHub.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[INI]
Filename: "{app}\.archaeohub-install.ini"; Section: "Installation"; Key: "ProductId"; String: "ADOCR.ArchaeoHub.Desktop"; Flags: uninsdeleteentry uninsdeletesectionifempty
Filename: "{app}\.archaeohub-install.ini"; Section: "Installation"; Key: "Version"; String: "{#PackageVersion}"; Flags: uninsdeleteentry

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Marker: String;
  Size: Int64;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    Marker := ExpandConstant('{app}\.archaeohub-install.ini');
    if FileSize64(Marker, Size) and (Size = 0) then
      DeleteFile(Marker);
  end;
end;

function DirectoryIsEmpty(const Directory: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := True;
  if FindFirst(AddBackslash(Directory) + '*', Entry) then
  begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then
        begin
          Result := False;
          Break;
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  ProductId: String;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    ProductId := GetIniString('Installation', 'ProductId', '', AddBackslash(WizardDirValue) + '.archaeohub-install.ini');
    if (ProductId <> 'ADOCR.ArchaeoHub.Desktop') and DirExists(WizardDirValue) and not DirectoryIsEmpty(WizardDirValue) then
    begin
      MsgBox('Elige una carpeta vacía para instalar la aplicación. Guarda tus proyectos en otra ubicación. Las actualizaciones pueden utilizar una instalación de ArchaeoHub Desktop identificada.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ProductId: String;
begin
  Result := '';
  NeedsRestart := False;
  ProductId := GetIniString('Installation', 'ProductId', '', AddBackslash(WizardDirValue) + '.archaeohub-install.ini');
  if (ProductId <> 'ADOCR.ArchaeoHub.Desktop') and DirExists(WizardDirValue) and not DirectoryIsEmpty(WizardDirValue) then
    Result := 'La carpeta elegida contiene archivos ajenos a esta instalación. Selecciona otra carpeta.';
end;

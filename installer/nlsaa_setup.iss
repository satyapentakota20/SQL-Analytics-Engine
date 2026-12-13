[Setup]
AppName=SQL Analytics Agent
AppVersion=1.0.0
AppPublisher=NLSAA
DefaultDirName={autopf}\NLSAA
DefaultGroupName=SQL Analytics Agent
OutputDir=output
OutputBaseFilename=NLSAA-Setup
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\NLSAA.exe
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &Desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
; Packaged NLSAA application folder from PyInstaller
Source: "..\dist\NLSAA\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; Optional bundled offline Ollama installer (place OllamaSetup.exe in installer\bundle\ if bundling)
; Source: "bundle\OllamaSetup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: ShouldInstallOllama

[Icons]
Name: "{group}\SQL Analytics Agent"; Filename: "{app}\NLSAA.exe"
Name: "{autodesktop}\SQL Analytics Agent"; Filename: "{app}\NLSAA.exe"; Tasks: desktopicon

[Run]
; If bundling OllamaSetup.exe locally, uncomment the line below:
; Filename: "{tmp}\OllamaSetup.exe"; Parameters: "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART"; StatusMsg: "Installing local model engine..."; Flags: waituntilterminated; Check: ShouldInstallOllama

; Configure RAM tier & ensure model is ready without opening the UI yet
Filename: "{app}\NLSAA.exe"; Parameters: "--setup-only --ram-tier {code:GetSelectedRamTier}"; StatusMsg: "Configuring local model for your system RAM..."; Flags: waituntilterminated

[Code]
var
  RamPage: TWizardPage;
  RamOver16Radio: TRadioButton;
  Ram16OrLessRadio: TRadioButton;

function ShouldInstallOllama: Boolean;
begin
  Result := not FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'))
            and not FileExists(ExpandConstant('{pf}\Ollama\ollama.exe'));
end;

procedure InitializeWizard;
var
  InfoLabel, OverLabel, UnderLabel: TNewStaticText;
begin
    RamPage := CreateCustomPage(
    wpSelectDir,
    'System RAM Configuration',
    'Select your computer RAM capacity so NLSAA can configure the right local model.'
  );

  InfoLabel := TNewStaticText.Create(RamPage);
  InfoLabel.Parent := RamPage.Surface;
  InfoLabel.Top := 8;
  InfoLabel.Left := 0;
  InfoLabel.Width := RamPage.SurfaceWidth;
  InfoLabel.Height := 32;
  InfoLabel.WordWrap := True;
  InfoLabel.Caption :=
    'Choose your system memory tier. Everything will be configured automatically with no manual commands.';

  RamOver16Radio := TRadioButton.Create(RamPage);
  RamOver16Radio.Parent := RamPage.Surface;
  RamOver16Radio.Top := 48;
  RamOver16Radio.Left := 0;
  RamOver16Radio.Width := RamPage.SurfaceWidth;
  RamOver16Radio.Height := 20;
  RamOver16Radio.Checked := True;
  RamOver16Radio.Caption := 'More than 16 GB RAM (Higher-accuracy model configuration)';

  OverLabel := TNewStaticText.Create(RamPage);
  OverLabel.Parent := RamPage.Surface;
  OverLabel.Top := 70;
  OverLabel.Left := 20;
  OverLabel.Width := RamPage.SurfaceWidth - 20;
  OverLabel.Height := 28;
  OverLabel.WordWrap := True;
  OverLabel.Font.Color := clGrayText;
  OverLabel.Caption := 'Best when your system has > 16 GB RAM for richer SQL generation and analysis.';

  Ram16OrLessRadio := TRadioButton.Create(RamPage);
  Ram16OrLessRadio.Parent := RamPage.Surface;
  Ram16OrLessRadio.Top := 108;
  Ram16OrLessRadio.Left := 0;
  Ram16OrLessRadio.Width := RamPage.SurfaceWidth;
  Ram16OrLessRadio.Height := 20;
  Ram16OrLessRadio.Caption := '16 GB RAM or less (Lightweight, faster model configuration)';

  UnderLabel := TNewStaticText.Create(RamPage);
  UnderLabel.Parent := RamPage.Surface;
  UnderLabel.Top := 130;
  UnderLabel.Left := 20;
  UnderLabel.Width := RamPage.SurfaceWidth - 20;
  UnderLabel.Height := 28;
  UnderLabel.WordWrap := True;
  UnderLabel.Font.Color := clGrayText;
  UnderLabel.Caption := 'Recommended for 8 GB–16 GB systems to keep memory usage light and responsive.';
end;

function GetSelectedRamTier(Param: String): String;
begin
  if Ram16OrLessRadio.Checked then
    Result := '16gb_or_less'
  else
    Result := 'over_16gb';
end;

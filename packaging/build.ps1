<#
Builds MediaVault Pro for Windows:
  dist\MediaVaultPro\                               the app folder (onedir build)
  dist\MediaVaultPro-<ver>-portable-win64.zip       portable: unzip and run
  dist\MediaVaultPro-<ver>-setup-win64.exe          installer (needs Inno Setup 6)

  powershell -ExecutionPolicy Bypass -File packaging\build.ps1 [-SkipFfmpeg] [-SkipInstaller] [-SkipTests]
#>
param(
  [switch]$SkipFfmpeg,
  [switch]$SkipInstaller,
  [switch]$SkipTests,
  [string]$Version
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root

function Py { & python @args; if ($LASTEXITCODE) { throw "python $args failed ($LASTEXITCODE)" } }

if (-not $Version) { $Version = (& python -c "import mediavault; print(mediavault.__version__)").Trim() }
Write-Host "== MediaVault Pro $Version =="

Write-Host "[1/6] Python packages"
Py -m pip install --disable-pip-version-check -q -r requirements.txt "pyinstaller>=6.6"

Write-Host "[2/6] ffmpeg"
New-Item -ItemType Directory -Force tools, build | Out-Null
if (-not $SkipFfmpeg -and -not (Test-Path tools\ffmpeg.exe)) {
  $zip = "build\ffmpeg.zip"
  $urls = @(
    "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip",
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip"
  )
  $ok = $false
  foreach ($u in $urls) {
    try { Write-Host "  downloading $u"; Invoke-WebRequest $u -OutFile $zip -UseBasicParsing; $ok = $true; break }
    catch { Write-Warning "  failed: $($_.Exception.Message)" }
  }
  if (-not $ok) { throw "Could not download ffmpeg. Put ffmpeg.exe and ffprobe.exe in tools\ or use -SkipFfmpeg." }
  Remove-Item -Recurse -Force build\ffmpeg -ErrorAction SilentlyContinue
  Expand-Archive $zip build\ffmpeg
  $bin = Get-ChildItem build\ffmpeg -Recurse -Filter ffmpeg.exe | Select-Object -First 1
  Copy-Item $bin.FullName, (Join-Path $bin.DirectoryName "ffprobe.exe") tools\
  $lic = Get-ChildItem build\ffmpeg -Recurse -Include LICENSE, LICENSE.txt | Select-Object -First 1
  if ($lic) { Copy-Item $lic.FullName tools\FFMPEG-LICENSE.txt }
}
$env:PATH = "$root\tools;$env:PATH"

if (-not $SkipTests) {
  Write-Host "[3/6] Tests"
  Py -m unittest discover -s tests
}

Write-Host "[4/6] PyInstaller"
Py -m PyInstaller --noconfirm --clean --log-level WARN `
  --onedir --console --name MediaVaultPro `
  --icon mediavault\app.ico `
  --add-data "mediavault\app.ico;mediavault" `
  --collect-submodules medialib --collect-submodules musicremaster --collect-submodules mediavault `
  --collect-all shazamio --collect-all shazamio_core --collect-submodules yt_dlp `
  --collect-data unidecode `
  packaging\entry.py

Write-Host "[5/6] Staging app folder"
$app = "dist\MediaVaultPro"
New-Item -ItemType Directory -Force "$app\tools", "$app\Video Tools", "$app\Music Tools" | Out-Null
Copy-Item windows\video\*.bat "$app\Video Tools\"
Copy-Item windows\music\*.bat "$app\Music Tools\"
Copy-Item README.md, config.example.json, ratings.example.csv, music-settings.example.json $app
Copy-Item tools\README.txt "$app\tools\"
Get-ChildItem tools -File | Where-Object { $_.Extension -in ".exe", ".txt" } | Copy-Item -Destination "$app\tools\"

& "$app\MediaVaultPro.exe" --version
if ($LASTEXITCODE) { throw "built EXE does not start" }

$portable = "dist\MediaVaultPro-$Version-portable-win64.zip"
Remove-Item $portable -ErrorAction SilentlyContinue
Compress-Archive -Path $app -DestinationPath $portable -CompressionLevel Optimal
Write-Host "  portable: $portable"

Write-Host "[6/6] Installer"
if ($SkipInstaller) { Write-Host "  skipped"; exit 0 }
$iscc = (Get-Command iscc.exe -ErrorAction SilentlyContinue).Source
if (-not $iscc) {
  foreach ($p in "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") {
    if (Test-Path $p) { $iscc = $p; break }
  }
}
if (-not $iscc) {
  Write-Warning "Inno Setup 6 not found, so no installer was built. Install it (winget install JRSoftware.InnoSetup) and re-run."
  exit 0
}
& $iscc /Q "/DAppVersion=$Version" packaging\MediaVaultPro.iss
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Write-Host "  installer: dist\MediaVaultPro-$Version-setup-win64.exe"

@echo off
rem One-time setup for running MediaVault Pro from source:
rem Python venv + dependencies + ffmpeg check. Not needed for the installer
rem or the portable zip, which already contain everything.
setlocal
cd /d "%~dp0.."
where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
%PY% --version >nul 2>nul || (
  echo Python 3.10+ is required. Install it with:  winget install Python.Python.3.12
  pause & exit /b 1
)
if not exist .venv %PY% -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || (echo Dependency install failed. & pause & exit /b 1)
where ffmpeg >nul 2>nul || if not exist tools\ffmpeg.exe (
  echo.
  echo ffmpeg was not found. Installing with winget...
  winget install -e --id Gyan.FFmpeg --accept-source-agreements --accept-package-agreements
  echo If winget is unavailable, download ffmpeg from https://www.gyan.dev/ffmpeg/builds/
  echo and copy ffmpeg.exe and ffprobe.exe into the "tools" folder here.
)
echo.
echo Setup complete. Start the app with windows\Start-MediaVaultPro.bat
pause

@echo off
rem Opens the MediaVault Pro window from source (after windows\setup.bat).
setlocal
set "ROOT=%~dp0.."
if exist "%ROOT%\dist\MediaVaultPro\MediaVaultPro.exe" (
  start "" "%ROOT%\dist\MediaVaultPro\MediaVaultPro.exe"
  exit /b
)
set "PYTHONPATH=%ROOT%;%PYTHONPATH%"
if exist "%ROOT%\.venv\Scripts\pythonw.exe" (
  start "" "%ROOT%\.venv\Scripts\pythonw.exe" -m mediavault
) else (
  start "" pythonw -m mediavault
)

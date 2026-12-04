@echo off
rem Command-line launcher:  mmr.bat audit "D:\Music"   (all options: mmr.bat --help)
rem Runs "MediaVaultPro music ...": the EXE when installed/portable, otherwise the Python source.
setlocal
set "HERE=%~dp0"
if exist "%HERE%..\MediaVaultPro.exe" (
  set "EXE=%HERE%..\MediaVaultPro.exe"
  goto exe
)
if exist "%HERE%..\..\dist\MediaVaultPro\MediaVaultPro.exe" (
  set "EXE=%HERE%..\..\dist\MediaVaultPro\MediaVaultPro.exe"
  goto exe
)
set "ROOT=%HERE%..\.."
set "PYTHONPATH=%ROOT%;%PYTHONPATH%"
set "PYTHONUTF8=1"
if exist "%ROOT%\.venv\Scripts\python.exe" (set "PY="%ROOT%\.venv\Scripts\python.exe"") else (
  where py >nul 2>nul
  if not errorlevel 1 (set "PY=py -3") else (set "PY=python")
)
%PY% -m mediavault music %*
exit /b
:exe
"%EXE%" music %*
exit /b

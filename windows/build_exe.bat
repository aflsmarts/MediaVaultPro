@echo off
rem Builds MediaVaultPro.exe, the portable zip and (if Inno Setup is
rem installed) the installer. Output goes to dist\. See packaging\build.ps1.
setlocal
cd /d "%~dp0.."
powershell -NoProfile -ExecutionPolicy Bypass -File packaging\build.ps1 %*
if errorlevel 1 (echo BUILD FAILED & pause & exit /b 1)
pause

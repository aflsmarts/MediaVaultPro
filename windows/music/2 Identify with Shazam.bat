@echo off
REM Fingerprint untagged or garbled songs with Shazam (writes only a report).
REM Drag a music folder onto this file, or double-click and paste a path.
setlocal
chcp 65001 >nul
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Music folder path: "
if "%TARGET%"=="" exit /b 1
call "%~dp0mmr.bat" identify "%TARGET%"
echo.
pause

@echo off
REM Copy a (remastered) folder to a USB stick in car-stereo order: numbered, ASCII names, 99 per folder.
setlocal
chcp 65001 >nul
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Source music folder: "
set /p "DRIVE=USB drive letter or folder (e.g. E:\): "
if "%TARGET%"=="" exit /b 1
if "%DRIVE%"=="" exit /b 1
call "%~dp0mmr.bat" pendrive "%TARGET%" "%DRIVE%" --profile car
choice /m "Copy to %DRIVE%"
if errorlevel 2 exit /b 0
call "%~dp0mmr.bat" pendrive "%TARGET%" "%DRIVE%" --profile car --apply
pause

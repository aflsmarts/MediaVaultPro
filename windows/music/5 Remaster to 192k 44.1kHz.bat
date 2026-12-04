@echo off
REM Make a "<folder> (remastered)" copy: MP3 192 kbps / 44.1 kHz stereo, loudness-normalised, clean tags.
setlocal
chcp 65001 >nul
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Music folder path: "
if "%TARGET%"=="" exit /b 1
call "%~dp0mmr.bat" remaster "%TARGET%" --normalize
choice /m "Start remastering (originals are not modified)"
if errorlevel 2 exit /b 0
call "%~dp0mmr.bat" remaster "%TARGET%" --normalize --apply
pause

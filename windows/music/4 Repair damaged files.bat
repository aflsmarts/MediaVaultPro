@echo off
REM Find files that fail to decode and repair them (originals backed up under _mmr\backup).
setlocal
chcp 65001 >nul
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Music folder path: "
if "%TARGET%"=="" exit /b 1
call "%~dp0mmr.bat" repair "%TARGET%"
choice /m "Repair these files"
if errorlevel 2 exit /b 0
call "%~dp0mmr.bat" repair "%TARGET%" --apply
pause

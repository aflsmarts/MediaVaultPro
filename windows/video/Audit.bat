@echo off
setlocal
title Media Library Manager - Audit
echo Scans video folders and writes a report. NOTHING is moved.
echo Tip: you can also drag one or more folders onto this file.
echo.
set "OUT=%USERPROFILE%\MediaLibrary_Report"
if not "%~1"=="" goto dropped
set "SRC="
set /p "SRC=Library folder to scan: "
if not defined SRC goto end
set "SRC=%SRC:"=%"
call "%~dp0_medialib.bat" audit "%SRC%" --out "%OUT%"
goto open
:dropped
call "%~dp0_medialib.bat" audit %* --out "%OUT%"
:open
if exist "%OUT%\report.html" start "" "%OUT%\report.html"
:end
pause

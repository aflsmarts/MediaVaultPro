@echo off
setlocal
title Media Library Manager - Find duplicates
echo Finds exact duplicate videos with multi-block hashing. NOTHING is moved.
echo Add --verify full after the folder for a full-file hash check (slower).
echo.
set "OUT=%USERPROFILE%\MediaLibrary_Report"
if not "%~1"=="" goto dropped
set "SRC="
set /p "SRC=Folder to check for duplicates: "
if not defined SRC goto end
set "SRC=%SRC:"=%"
call "%~dp0_medialib.bat" dupes "%SRC%" --out "%OUT%"
goto open
:dropped
call "%~dp0_medialib.bat" dupes %* --out "%OUT%"
:open
if exist "%OUT%\duplicates.csv" start "" "%OUT%\report.html"
:end
pause

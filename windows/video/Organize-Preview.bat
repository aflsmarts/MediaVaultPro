@echo off
setlocal
title Media Library Manager - Preview organise
echo Builds a move plan and a report. NOTHING is moved yet.
echo Run Organize-Apply.bat afterwards to carry out the plan.
echo.
set "OUT=%USERPROFILE%\MediaLibrary_Report"
set "SRC="
set "DEST="
set /p "SRC=Library folder to organise: "
if not defined SRC goto end
set /p "DEST=Destination for the organised library: "
if not defined DEST goto end
set "SRC=%SRC:"=%"
set "DEST=%DEST:"=%"
call "%~dp0_medialib.bat" organize "%SRC%" --dest "%DEST%" --out "%OUT%"
if exist "%OUT%\report.html" start "" "%OUT%\report.html"
:end
pause

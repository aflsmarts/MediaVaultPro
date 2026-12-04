@echo off
setlocal
title Media Library Manager - Undo
set "OUT=%USERPROFILE%\MediaLibrary_Report"
if not exist "%OUT%\undo_log.jsonl" (
  echo No undo log found in %OUT%.
  goto end
)
echo Moves every file from the last applied plan back where it was.
choice /c YN /m "Continue"
if errorlevel 2 goto end
call "%~dp0_medialib.bat" undo --log "%OUT%\undo_log.jsonl"
:end
pause

@echo off
setlocal
title Media Library Manager - Apply plan
set "OUT=%USERPROFILE%\MediaLibrary_Report"
if not exist "%OUT%\plan.json" (
  echo No plan found in %OUT%. Run Organize-Preview.bat first.
  goto end
)
echo This MOVES files according to %OUT%\plan.json
echo Nothing is deleted. Undo.bat can move everything back.
echo.
call "%~dp0_medialib.bat" apply --plan "%OUT%\plan.json"
:end
pause

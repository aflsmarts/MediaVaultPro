@echo off
setlocal
set "HERE=%~dp0"
if exist "%HERE%MediaLibraryManager.exe" (
  start "" "%HERE%MediaLibraryManager.exe"
  exit /b
)
set "PYTHONPATH=%HERE%..;%PYTHONPATH%"
where pyw >nul 2>nul
if %ERRORLEVEL%==0 (start "" pyw -3 -m medialib gui) else (start "" pythonw -m medialib gui)

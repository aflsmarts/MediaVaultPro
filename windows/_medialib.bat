@echo off
rem Shared helper: runs medialib.exe if it sits next to this file,
rem otherwise runs the Python source (needs Python 3.9+ on PATH).
setlocal
set "HERE=%~dp0"
if exist "%HERE%medialib.exe" goto exe
set "PYTHONPATH=%HERE%..;%PYTHONPATH%"
where py >nul 2>nul
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")
%PY% -m medialib %*
exit /b
:exe
"%HERE%medialib.exe" %*
exit /b

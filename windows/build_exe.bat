@echo off
rem Builds medialib.exe (command line) and MediaLibraryManager.exe (window)
rem with PyInstaller, then packages them with the launchers into
rem dist\MediaLibraryManager and dist\MediaLibraryManager-win64.zip
setlocal
cd /d "%~dp0.."
where py >nul 2>nul
if %ERRORLEVEL%==0 (set "PY=py -3") else (set "PY=python")

echo [1/4] Installing PyInstaller...
%PY% -m pip install --upgrade pyinstaller || goto fail

echo [2/4] Running tests...
%PY% -m unittest discover -s tests || goto fail

echo [3/4] Building EXEs...
%PY% -m PyInstaller --noconfirm --clean --onefile --console --name medialib run_cli.py || goto fail
%PY% -m PyInstaller --noconfirm --clean --onefile --windowed --name MediaLibraryManager run_gui.py || goto fail

echo [4/4] Packaging...
set "PKG=dist\MediaLibraryManager"
if exist "%PKG%" rmdir /s /q "%PKG%"
mkdir "%PKG%"
move /y dist\medialib.exe "%PKG%\" >nul
move /y dist\MediaLibraryManager.exe "%PKG%\" >nul
for %%F in (windows\*.bat) do if /i not "%%~nxF"=="build_exe.bat" copy /y "%%F" "%PKG%\" >nul
copy /y README.md "%PKG%\" >nul
copy /y config.example.json "%PKG%\" >nul
copy /y ratings.example.csv "%PKG%\" >nul
mkdir "%PKG%\tools"
copy /y tools\README.txt "%PKG%\tools\" >nul
if exist tools\ffprobe.exe copy /y tools\ffprobe.exe "%PKG%\tools\" >nul
if exist tools\ffmpeg.exe copy /y tools\ffmpeg.exe "%PKG%\tools\" >nul
powershell -NoProfile -Command "Compress-Archive -Path '%PKG%\*' -DestinationPath 'dist\MediaLibraryManager-win64.zip' -Force" || goto fail

echo.
echo Done: %CD%\%PKG%
echo       %CD%\dist\MediaLibraryManager-win64.zip
pause
exit /b 0
:fail
echo.
echo BUILD FAILED
pause
exit /b 1

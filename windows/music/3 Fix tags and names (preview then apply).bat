@echo off
REM Clean junk/mojibake, fill tags (ID3v2.3 + ID3v1), rename files. Shows a preview first.
setlocal
chcp 65001 >nul
set "TARGET=%~1"
if "%TARGET%"=="" set /p "TARGET=Music folder path: "
if "%TARGET%"=="" exit /b 1
echo Profiles: default, tamil, nasheed, car
set /p "PROFILE=Profile [default]: "
if "%PROFILE%"=="" set PROFILE=default
call "%~dp0mmr.bat" tag "%TARGET%" --profile %PROFILE%
call "%~dp0mmr.bat" rename "%TARGET%" --profile %PROFILE%
echo.
choice /m "Apply these tag and name changes"
if errorlevel 2 exit /b 0
call "%~dp0mmr.bat" tag "%TARGET%" --profile %PROFILE% --apply
call "%~dp0mmr.bat" rename "%TARGET%" --profile %PROFILE% --apply
echo Done. To reverse the last step: mmr.bat undo "%TARGET%" --apply
pause

@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Setup-Tools.ps1" %*
set "SETUP_RESULT=%errorlevel%"
pause
exit /b %SETUP_RESULT%

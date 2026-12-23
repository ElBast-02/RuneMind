@echo off
rem Starts RuneMind with made-up items and bosses. No private data is needed.
rem Double-click this file, or type demo-runemind in the project folder.
cd /d "%~dp0"
if not defined RUNEMIND_MAILPIT_EXE if exist "%~dp0mailpit.exe" set "RUNEMIND_MAILPIT_EXE=%~dp0mailpit.exe"
if not defined RUNEMIND_MAILPIT_EXE set "RUNEMIND_MAILPIT_EXE=%USERPROFILE%\OneDrive\Desktop\Mailtip\mailpit.exe"

echo Checking the Python packages...
python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

echo Preparing the demo database...
python -m backend.local_demo
if errorlevel 1 goto failed
goto end

:failed
echo.
echo RuneMind did not start. Copy the message above.

:end
pause

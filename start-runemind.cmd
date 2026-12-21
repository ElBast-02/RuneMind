@echo off
rem Starts your main RuneMind website with a local inbox for its emails.
rem Double-click this file, or type start-runemind in the project folder.
cd /d "%~dp0"
if not defined RUNEMIND_MAILPIT_EXE set "RUNEMIND_MAILPIT_EXE=%USERPROFILE%\OneDrive\Desktop\Mailtip\mailpit.exe"

echo Checking the Python packages...
python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

echo Starting RuneMind...
python -m backend.local_main
if errorlevel 1 goto failed
goto end

:failed
echo.
echo RuneMind did not start. Copy the message above.

:end
pause

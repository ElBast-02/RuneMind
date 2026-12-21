@echo off
rem Starts the normal RuneMind website on a separate test database.
rem Double-click this file, or type test-runemind in the project folder.
cd /d "%~dp0"
set "RESEARCH=%USERPROFILE%\RuneMind-Research"
if not defined RUNEMIND_MAILPIT_EXE set "RUNEMIND_MAILPIT_EXE=%USERPROFILE%\OneDrive\Desktop\Mailtip\mailpit.exe"

echo Checking the Python packages...
python -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed

echo Preparing the test database. This can take a minute...
python -m backend.local_test --research "%RESEARCH%"
if errorlevel 1 goto failed
goto end

:failed
echo.
echo RuneMind did not start. Copy the message above.

:end
pause

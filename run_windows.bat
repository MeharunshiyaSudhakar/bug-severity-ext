@echo off
rem Severity Triage System - one-click start on Windows.
rem First run: makes a private Python environment in .venv, installs the packages and loads the demo data.
rem Later runs: starts the server and opens http://localhost:8000 in your browser. Close this window to stop.
setlocal
cd /d "%~dp0"
title Severity Triage System
if "%PORT%"=="" set "PORT=8000"

set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY set "PY=python"
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>nul
if errorlevel 1 goto :nopython

if exist ".venv\installed.ok" goto :ready
echo Creating a private Python environment in .venv and installing packages - first run only, it takes a few minutes...
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv
if errorlevel 1 goto :fail
".venv\Scripts\python.exe" -m pip install --upgrade pip
".venv\Scripts\python.exe" -m pip install -r app\requirements.txt
if errorlevel 1 goto :fail
echo ok> ".venv\installed.ok"

:ready
set "VPY=%~dp0.venv\Scripts\python.exe"
cd /d "%~dp0app\backend"
if exist triage.db goto :serve
echo Setting up the database with the demo users and the MSR 2013 history - first run only...
"%VPY%" -m triage.cli demo-data
if errorlevel 1 goto :fail
"%VPY%" -m triage.cli replay
if errorlevel 1 goto :fail

:serve
echo.
echo   Severity Triage System:  http://localhost:%PORT%
echo   Demo sign-ins, password demo1234:  admin@demo.local  triager@demo.local  reporter@demo.local
echo   API documentation:  http://localhost:%PORT%/docs
echo   Close this window to stop the server.
echo.
start "" /b powershell -NoProfile -WindowStyle Hidden -Command "Start-Sleep -Seconds 4; Start-Process 'http://localhost:%PORT%'"
"%VPY%" -m uvicorn api:app --host 127.0.0.1 --port %PORT%
goto :eof

:nopython
echo Python 3.12 or newer is needed.
echo Install it from https://www.python.org/downloads/ - tick "Add python.exe to PATH" - then run this file again.
pause
exit /b 1

:fail
echo.
echo Something went wrong - see the messages above. To start again from scratch, delete the .venv folder.
pause
exit /b 1

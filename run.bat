@echo off
setlocal
cd /d "%~dp0"
title RescueSync AI - Local Server

echo ============================================
echo       RescueSync AI - Local Server
echo ============================================
echo.

where python >nul 2>nul
if errorlevel 1 goto NO_PYTHON

set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
if not exist ".venv\Scripts\python.exe" goto CREATE_VENV
goto CHECK_PACKAGES

:CREATE_VENV
echo [1/3] Creating Python virtual environment...
python -m venv .venv
if errorlevel 1 goto VENV_FAILED
set "PY=.venv\Scripts\python.exe"

:CHECK_PACKAGES
echo.
echo [2/3] Checking and installing required packages...
"%PY%" -m pip install -r backend\requirements.txt
if errorlevel 1 goto INSTALL_FAILED

echo.
echo [3/3] Starting RescueSync AI...
echo.
echo Keep this window open while using the application.
echo When the server is ready, open http://127.0.0.1:8000 in Chrome.
echo.
"%PY%" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto SERVER_FAILED
goto END

:NO_PYTHON
echo [ERROR] Python was not found.
echo Install Python 3.12 or newer and select "Add Python to PATH" during installation.
pause
exit /b 1

:VENV_FAILED
echo [ERROR] Could not create the Python virtual environment.
pause
exit /b 1

:INSTALL_FAILED
echo [ERROR] Required packages could not be installed. Check your internet connection.
pause
exit /b 1

:SERVER_FAILED
echo [ERROR] The server stopped or could not start. Read the error above.
pause
exit /b 1

:END
pause

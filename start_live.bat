@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title NeuroCircuit v0.5.1 - Live Server

echo ===================================================
echo   NeuroCircuit - Local Game Launcher

echo ===================================================
echo.
echo Working directory: %CD%
echo.
if not exist "server.py" (
  echo ERROR: server.py not found. Please extract the FULL zip file first.
  goto :done
)
where py >nul 2>&1
if not errorlevel 1 (
  set "PY=py"
) else (
  where python >nul 2>&1
  if not errorlevel 1 (
    set "PY=python"
  ) else (
    echo ERROR: Python is not installed or not on PATH.
    echo Install Python 3.11–3.13 from python.org
    goto :done
  )
)

echo Python command: %PY%
%PY% --version
if errorlevel 1 goto :done

echo.
echo [1/2] Installing requirements ...
%PY% -m pip install -r "requirements.txt"
if errorlevel 1 (
  echo.
  echo ERROR: pip install failed. Please copy the error above.
  goto :done
)
echo.
echo [2/2] Starting live game server on http://127.0.0.1:8765

echo If the browser cannot connect, check errors shown here.
echo Keep this window open; press Ctrl+C to stop the server.
echo.
%PY% -u "server.py"
if errorlevel 1 echo ERROR: server exited with an error. Copy the text shown above.
:done
echo.
echo This window will not close until you press any key.
pause

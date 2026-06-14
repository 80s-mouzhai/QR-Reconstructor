@echo off
setlocal enabledelayedexpansion

:: ============================================================================
::  QR Reconstructor - Startup Script (Windows)
::  Copyright (c) 2026 QR Reconstructor Authors
::  License: Non-Commercial Use Only — see LICENSE file for full terms.
::  Copyright (c) 2026 QR Reconstructor Authors
::  License: Non-Commercial Use Only — see LICENSE file for full terms.
::
::  Checks for and terminates any existing service on port 8080 before launch.
:: ============================================================================

set PORT=8080
set PROJECT_DIR=%~dp0

echo.
echo ====================================================
echo        QR Reconstructor - Service Launcher
echo ====================================================
echo.

cd /d "%PROJECT_DIR%"

:: ---------------------------------------------------------------------------
:: Step 1 - Check for existing service on the target port
:: ---------------------------------------------------------------------------
echo [1/3] Checking port %PORT% for existing services ...

for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%PORT% " ^| findstr "LISTENING"') do (
    set OLD_PID=%%a
    goto :found
)
echo        No service found on port %PORT%.
goto :start_app

:: ---------------------------------------------------------------------------
:: Step 2 - Kill the old process
:: ---------------------------------------------------------------------------
:found
echo        Found existing process PID: !OLD_PID! on port %PORT%.
echo [2/3] Terminating old process (PID !OLD_PID!) ...

taskkill /PID !OLD_PID! /F >nul 2>&1
if %errorlevel% equ 0 (
    echo        Old process terminated successfully.
) else (
    echo        Warning: Could not terminate PID !OLD_PID!. It may have already exited.
)

:: Brief pause to let the port fully release
timeout /t 1 /nobreak >nul

:: ---------------------------------------------------------------------------
:: Step 3 - Launch the application
:: ---------------------------------------------------------------------------
:start_app
echo [3/3] Starting QR Reconstructor on port %PORT% ...

:: Open browser (runs in background, may show loading until server is ready)
start "" http://localhost:%PORT%

echo.
echo ====================================================
echo   Service running at: http://localhost:%PORT%
echo   Press Ctrl+C to stop.
echo ====================================================
echo.

python app.py
pause

@echo off
REM ============================================================
REM  Exam Analyzer - Start the web app
REM ============================================================

cd /d "%~dp0"

if not exist "venv\Scripts\activate.bat" (
    echo Virtual environment not found.
    echo Please run setup.bat first.
    echo.
    pause
    exit /b 1
)

call venv\Scripts\activate.bat

echo.
echo Starting Exam Analyzer...
echo The browser will open shortly. To stop, close this window.
echo.

REM Open the browser after a short delay so the server has time to start
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000"

python -m execution.serve

pause

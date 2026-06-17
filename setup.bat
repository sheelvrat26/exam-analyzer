@echo off
REM ============================================================
REM  Exam Analyzer - One-time setup
REM  Creates a Python virtual environment and installs everything
REM ============================================================

cd /d "%~dp0"

echo.
echo === Exam Analyzer setup ===
echo.

REM --- Check Python is installed ---
where python >nul 2>nul
if errorlevel 1 (
    echo ERROR: Python is not installed or not on PATH.
    echo Please install Python 3.10 or newer from https://www.python.org/downloads/windows/
    echo IMPORTANT: tick "Add Python to PATH" during install.
    echo.
    pause
    exit /b 1
)

python --version

REM --- Create the virtual environment if missing ---
if not exist "venv\Scripts\activate.bat" (
    echo Creating Python virtual environment...
    python -m venv venv
    if errorlevel 1 (
        echo ERROR: failed to create virtual environment.
        pause
        exit /b 1
    )
) else (
    echo Virtual environment already exists.
)

REM --- Install requirements ---
echo Installing Python packages (this may take a few minutes)...
call venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
if errorlevel 1 (
    echo ERROR: pip install failed. Check your internet connection.
    pause
    exit /b 1
)

REM --- Copy .env.example to .env if missing ---
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo Created .env file with default settings.
)

echo.
echo ============================================================
echo Setup complete.
echo.
echo Next steps:
echo   1. Open LM Studio and start its local server.
echo   2. Double-click run.bat to launch the app.
echo ============================================================
echo.
pause

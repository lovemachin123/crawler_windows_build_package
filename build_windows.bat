@echo off
echo ===================================================
echo  Data Intelligence Suite - Windows Build Script
echo ===================================================
echo.

echo [1/4] Checking Python installation...
set "PYTHON_CMD="

python --version >nul 2>&1
if %errorlevel%==0 (
    set "PYTHON_CMD=python"
) else (
    py --version >nul 2>&1
    if %errorlevel%==0 (
        set "PYTHON_CMD=py"
    )
)

if "%PYTHON_CMD%"=="python" (
    echo Found python in PATH.
)
if "%PYTHON_CMD%"=="py" (
    echo Found py launcher.
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] Python is not installed or not in PATH!
    echo Please install Python and check Add Python to PATH during setup.
    echo Python download link: https://www.python.org/downloads/
    pause
    exit /b 1
)

echo Found Python command: %PYTHON_CMD%
echo [2/4] Setting up Python virtual environment...
if not exist venv (
    %PYTHON_CMD% -m venv venv
)
call venv\Scripts\activate.bat

echo [3/4] Installing required libraries...
python -m pip install --upgrade pip
pip install -r requirements.txt

echo [4/4] Building single EXE file...
python -m PyInstaller --noconfirm --onefile --windowed --add-data "settings.json;." --icon app_icon.ico data_intelligence_suite.py

if %errorlevel%==0 (
    echo.
    echo ===================================================
    echo  [SUCCESS] Build completed!
    echo  Executable is created at: dist\data_intelligence_suite.exe
    echo ===================================================
) else (
    echo.
    echo [ERROR] Build failed! Check the logs above.
)
pause

@echo off
cd /d "%~dp0"
rem The check fails if setup has not run yet or the folder has been moved.
".venv\Scripts\python.exe" -c "import PIL, psutil" >nul 2>&1
if errorlevel 1 (
    call install.bat
    exit /b
)
start "" ".venv\Scripts\pythonw.exe" "app\main.py"

@echo off
rem One-time setup: private Python, packages, engine and models, all inside this folder.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap.ps1"
if errorlevel 1 (
    echo.
    echo Setup failed. Read the message above, then run install.bat again.
    pause
)

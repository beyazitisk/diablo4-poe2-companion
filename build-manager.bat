@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv not found in %~dp0
    pause
    exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" -m d4companion.overlay.build_manager

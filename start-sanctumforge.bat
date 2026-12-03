@echo off
setlocal
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv not found in %~dp0
    echo Run: py -3.12 -m venv .venv ^&^& .venv\Scripts\pip.exe install -e ".[onnx,dev]"
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0run-overlay.ps1" %*
if errorlevel 1 (
    echo.
    echo SanctumForge exited with an error.
    pause
)

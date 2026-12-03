@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   SanctumForge - Portable Windows .exe Builder (D4 + PoE 2)
echo ============================================================

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv bulunamadi / .venv not found.
    echo Once "python -m venv .venv" ve "pip install -e .[overlay]" calistirin.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo [1/2] PyInstaller kuruluyor / Installing PyInstaller...
    ".venv\Scripts\pip.exe" install pyinstaller
    if errorlevel 1 (
        echo [ERROR] PyInstaller kurulumu basarisiz.
        pause
        exit /b 1
    )
)

echo [2/2] Tasinabilir Windows paketi olusturuluyor / Building portable bundle...
".venv\Scripts\pyinstaller.exe" --noconfirm d4companion.spec
if errorlevel 1 (
    echo [ERROR] PyInstaller derlemesi basarisiz.
    pause
    exit /b 1
)

echo.
echo [OK] Hazir! / Ready:
echo   dist\SanctumForge\SanctumForge.exe
echo.
pause

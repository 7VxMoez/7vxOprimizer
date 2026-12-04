@echo off
setlocal enabledelayedexpansion
title 7vxOptimizer - Build
cd /d "%~dp0"

echo ============================================
echo   7vxOptimizer - GameLoop, Windows ^& Mouse Optimizer
echo ============================================

where python >nul 2>nul
if errorlevel 1 (
    echo [!] Python not found on PATH.
    exit /b 1
)

echo [1/5] Installing Python dependencies...
python -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 (
    echo [!] Dependency install failed.
    exit /b 1
)

echo [2/5] Running self-tests...
python tests\selftest.py
if errorlevel 1 (
    echo [!] Self-tests failed.
    exit /b 1
)
python tests\ui_smoke.py
if errorlevel 1 (
    echo [!] UI smoke test failed.
    exit /b 1
)

echo [3/5] Generating app icon...
python tools\make_icon.py

echo [4/5] Compiling with PyInstaller...
python -m PyInstaller --noconfirm --clean 7vxOptimizer.spec
if errorlevel 1 (
    echo [!] PyInstaller build failed.
    exit /b 1
)

echo [5/5] Done.
echo.
echo   Output: dist\7vxOptimizer.exe
echo   Connect an Android device with USB debugging enabled, then use the editor.
echo.
endlocal


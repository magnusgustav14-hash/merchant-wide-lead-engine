@echo off
title Merchant Wide Lead Engine
cd /d "%~dp0"

where python >nul 2>nul
if errorlevel 1 (
    echo.
    echo   [ERROR] Python was not found on this PC.
    echo   Install it from https://www.python.org/downloads/
    echo   and make sure "Add python.exe to PATH" is ticked during setup.
    echo.
    pause
    exit /b 1
)

echo Starting Merchant Wide Lead Engine...
start "Merchant Wide Lead Engine" /min python server.py
timeout /t 2 /nobreak >nul
start "" http://localhost:8080
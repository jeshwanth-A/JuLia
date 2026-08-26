@echo off
title Forge JuLia Always-On
cd /d "%~dp0"
echo Installing + starting fail-proof Forge remote...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0always_on.ps1" -Mode install
echo.
echo Status:
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0always_on.ps1" -Mode status
echo.
echo Leave this laptop plugged in. Close the lid only if lid-do-nothing is set.
echo Press any key to close this window (watchdog keeps running in background).
pause >nul

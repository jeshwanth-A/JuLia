@echo off
setlocal
cd /d "%~dp0"
set FORGE_REMOTE_PORT=8790
set FORGE_REMOTE_ACCESS_KEY=eYXK8nYuNb6T0OGbbGOd8hsQ9H4h
set FORGE_API_BASE=http://127.0.0.1:8000
set FORGE_REMOTE_PROJECT_ID=63d60f63-a1e1-4998-bb0e-324ab8a921a1
set FORGE_DEV_BYPASS=developer
set FORGE_REMOTE_BIND=0.0.0.0
if not exist logs mkdir logs
:loop
powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8790/health -TimeoutSec 1).StatusCode | Out-Null; exit 0 } catch { exit 1 }"
if %ERRORLEVEL%==0 (
  timeout /t 5 /nobreak >nul
  goto loop
)
echo [%date% %time%] starting>> logs\watch.log
node server.mjs >> logs\remote.stdout.log 2>> logs\remote.stderr.log
echo [%date% %time%] exited %ERRORLEVEL%>> logs\watch.log
timeout /t 1 /nobreak >nul
goto loop

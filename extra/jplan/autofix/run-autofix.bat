@echo off
setlocal

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%..\..\..") do set "REPO_ROOT=%%~fI"
set "PROMPT_FILE=%SCRIPT_DIR%prompt.md"

where opencode >nul 2>nul
if errorlevel 1 (
  echo Error: opencode was not found on PATH.
  exit /b 1
)

if not exist "%PROMPT_FILE%" (
  echo Error: prompt file not found: "%PROMPT_FILE%"
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$prompt = [string](Get-Content -LiteralPath '%PROMPT_FILE%' -Raw); & opencode run -m 'github-copilot/gpt-5.4' --variant 'xhigh' --dir '%REPO_ROOT%' $prompt"
exit /b %errorlevel%

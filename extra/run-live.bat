@echo off
setlocal
for %%I in ("%~dp0..") do set "REPO_ROOT=%%~fI"
call "%REPO_ROOT%\run-live.bat" %*
exit /b %errorlevel%

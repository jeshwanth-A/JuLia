@echo off
setlocal EnableExtensions

set "SCRIPT_DIR=%~dp0"
for %%I in ("%SCRIPT_DIR%.") do set "REPO_ROOT=%%~fI"

set "KEY=%REPO_ROOT%\extra\forgefora-prod-01_key.pem"
set "ARCHIVE=%TEMP%\forgefora-deploy.tar"
set "REMOTE_USER=azureuser"
set "REMOTE_HOST=20.193.252.114"
set "REMOTE_ARCHIVE=/tmp/forgefora-deploy.tar"
set "REMOTE_APP_DIR=/srv/forge/app"
set "REMOTE_ENV_FILE=/srv/forge/config/.env.production"
set "HEALTH_URL=https://forgefora.com/health"
set "COMMIT_MESSAGE=%*"

if not exist "%REPO_ROOT%\.git" (
  echo Error: "%REPO_ROOT%" is not a git repository.
  exit /b 1
)

if not exist "%KEY%" (
  echo Error: Azure key not found: "%KEY%"
  exit /b 1
)

where git >nul 2>nul
if errorlevel 1 (
  echo Error: git was not found on PATH.
  exit /b 1
)

where ssh >nul 2>nul
if errorlevel 1 (
  echo Error: ssh was not found on PATH.
  exit /b 1
)

where scp >nul 2>nul
if errorlevel 1 (
  echo Error: scp was not found on PATH.
  exit /b 1
)

where curl.exe >nul 2>nul
if errorlevel 1 (
  echo Error: curl.exe was not found on PATH.
  exit /b 1
)

for /f "usebackq delims=" %%I in (`git -C "%REPO_ROOT%" rev-parse --abbrev-ref HEAD 2^>nul`) do set "CURRENT_BRANCH=%%I"
if /I not "%CURRENT_BRANCH%"=="main" (
  echo Error: current branch is "%CURRENT_BRANCH%". Switch to main before deploying.
  exit /b 1
)

set "HAS_CHANGES="
for /f "usebackq delims=" %%I in (`git -C "%REPO_ROOT%" status --porcelain --untracked-files=all`) do (
  set "HAS_CHANGES=1"
  goto :status_checked
)

:status_checked
if defined HAS_CHANGES (
  echo Staging local changes...
  git -C "%REPO_ROOT%" add -A
  if errorlevel 1 exit /b 1

  for /f "usebackq delims=" %%I in (`git -C "%REPO_ROOT%" diff --cached --name-only`) do (
    call :check_staged_file "%%I"
    if errorlevel 1 exit /b 1
  )

) else (
  echo No local changes found. Deploying the current HEAD.
)

if defined HAS_CHANGES if not defined COMMIT_MESSAGE set /p "COMMIT_MESSAGE=Commit message: "

if defined HAS_CHANGES if not defined COMMIT_MESSAGE (
  echo Error: commit message is required when local changes exist.
  exit /b 1
)

if defined HAS_CHANGES (
  echo Creating commit...
  git -C "%REPO_ROOT%" commit -m "%COMMIT_MESSAGE%"
  if errorlevel 1 exit /b 1
)

echo Pushing main to GitHub...
git -C "%REPO_ROOT%" push origin main
if errorlevel 1 exit /b 1

echo Creating deploy archive...
git -C "%REPO_ROOT%" archive --format=tar -o "%ARCHIVE%" HEAD
if errorlevel 1 exit /b 1

echo Copying archive to Azure VM...
scp -i "%KEY%" "%ARCHIVE%" %REMOTE_USER%@%REMOTE_HOST%:%REMOTE_ARCHIVE%
if errorlevel 1 goto :cleanup

echo Replacing server app snapshot...
ssh -i "%KEY%" %REMOTE_USER%@%REMOTE_HOST% "sudo rm -rf %REMOTE_APP_DIR% && sudo mkdir -p %REMOTE_APP_DIR% && sudo tar -xf %REMOTE_ARCHIVE% -C %REMOTE_APP_DIR% && sudo chown -R %REMOTE_USER%:%REMOTE_USER% %REMOTE_APP_DIR% && rm -f %REMOTE_ARCHIVE%"
if errorlevel 1 goto :cleanup

echo Rebuilding production containers...
ssh -i "%KEY%" %REMOTE_USER%@%REMOTE_HOST% "cd %REMOTE_APP_DIR% && sudo docker compose --env-file %REMOTE_ENV_FILE% -f docker-compose.prod.yml up -d --build"
if errorlevel 1 goto :cleanup

:cleanup
set "SCRIPT_EXIT=%ERRORLEVEL%"
if exist "%ARCHIVE%" del /f /q "%ARCHIVE%" >nul 2>nul
if not "%SCRIPT_EXIT%"=="0" exit /b %SCRIPT_EXIT%

echo Verifying public health endpoint...
curl.exe --fail --silent --show-error "%HEALTH_URL%"
if errorlevel 1 exit /b 1

echo.
echo Live deploy completed.
exit /b 0

:check_staged_file
set "STAGED_FILE=%~1"

if /I "%STAGED_FILE%"=="extra/forgefora-prod-01_key.pem" (
  echo Error: refusing to commit the Azure private key: %STAGED_FILE%
  exit /b 1
)

echo(%STAGED_FILE%| findstr /R /I "^extra/client_secret_.*\.json$" >nul
if not errorlevel 1 (
  echo Error: refusing to commit the Google client secret: %STAGED_FILE%
  exit /b 1
)

echo(%STAGED_FILE%| findstr /R /I "^extra/.*_key\.pem$" >nul
if not errorlevel 1 (
  echo Error: refusing to commit a PEM key file: %STAGED_FILE%
  exit /b 1
)

exit /b 0

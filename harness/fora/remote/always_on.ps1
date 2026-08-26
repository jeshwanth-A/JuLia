# Forge / JuLia Remote always-on supervisor (Windows PowerShell 5.1+)
# Modes: start | watch | install | uninstall | status | stop | harden

[CmdletBinding()]
param(
  [ValidateSet("start", "watch", "install", "uninstall", "status", "stop", "harden")]
  [string]$Mode = "watch",
  [int]$Port = 8790,
  [int]$ApiPort = 8000,
  [int]$PollSeconds = 15,
  [switch]$NoTunnel,
  [switch]$NoApi
)

$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$repoRoot = (Resolve-Path (Join-Path $here "..\..")).Path
$logDir = Join-Path $here "logs"
$statePath = Join-Path $logDir "always-on-state.json"
$supervisorLog = Join-Path $logDir "always-on.log"
$pidPath = Join-Path $logDir "always-on.pid"

$AccessKey = "eYXK8nYuNb6T0OGbbGOd8hsQ9H4h"
if ($env:FORGE_REMOTE_ACCESS_KEY) { $AccessKey = $env:FORGE_REMOTE_ACCESS_KEY }

$ProjectId = "63d60f63-a1e1-4998-bb0e-324ab8a921a1"
if ($env:FORGE_REMOTE_PROJECT_ID) { $ProjectId = $env:FORGE_REMOTE_PROJECT_ID }

$ApiBase = "http://127.0.0.1:$ApiPort"
if ($env:FORGE_API_BASE) { $ApiBase = $env:FORGE_API_BASE }

$Python = Join-Path $repoRoot ".venv\Scripts\python.exe"
$PythonArgsPrefix = @()
if (-not (Test-Path $Python)) {
  $pyCmd = Get-Command py -ErrorAction SilentlyContinue
  if ($pyCmd) {
    $Python = $pyCmd.Source
    $PythonArgsPrefix = @("-3.12")
  } else {
    $Python = "python"
  }
}

$TaskWatch = "ForgeJuLia-AlwaysOn-Watch"
$TaskKeepalive = "ForgeJuLia-AlwaysOn-Keepalive"
$StartupName = "ForgeJuLia-AlwaysOn.cmd"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

function Write-Log {
  param([string]$Message, [string]$Level = "INFO")
  $line = "[{0}] [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Level, $Message
  Add-Content -Path $supervisorLog -Value $line -Encoding utf8
  Write-Host $line
}

function Test-UrlOk {
  param([string]$Url, [int]$TimeoutSec = 2)
  try {
    $r = Invoke-WebRequest -UseBasicParsing -Uri $Url -TimeoutSec $TimeoutSec
    if ($r.StatusCode -ge 200 -and $r.StatusCode -lt 500) { return $true }
    return $false
  } catch {
    return $false
  }
}

function Test-ApiHealthy {
  if (Test-UrlOk "$ApiBase/docs") { return $true }
  if (Test-UrlOk "$ApiBase/health") { return $true }
  if (Test-UrlOk "$ApiBase/openapi.json") { return $true }
  return $false
}

function Test-RemoteHealthy {
  return (Test-UrlOk "http://127.0.0.1:$Port/health")
}

function Find-TailscaleExe {
  $candidates = @(
    "$env:ProgramFiles\Tailscale\tailscale.exe",
    "${env:ProgramFiles(x86)}\Tailscale\tailscale.exe",
    "$env:LOCALAPPDATA\Tailscale\tailscale.exe"
  )
  foreach ($c in $candidates) {
    if (Test-Path $c) { return $c }
  }
  $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  return $null
}

function Get-TailscaleIpv4 {
  $ts = Find-TailscaleExe
  if (-not $ts) { return $null }
  try {
    $ip = & $ts ip -4 2>$null | Select-Object -First 1
    if ($ip) { return ([string]$ip).Trim() }
  } catch {}
  return $null
}

function Get-TailscaleMagicDns {
  $ts = Find-TailscaleExe
  if (-not $ts) { return "msi.tailc58fc5.ts.net" }
  try {
    $jsonText = & $ts status --json 2>$null
    if ($jsonText) {
      $dns = $jsonText | ConvertFrom-Json
      if ($dns.Self -and $dns.Self.DNSName) {
        return ([string]$dns.Self.DNSName).TrimEnd(".")
      }
    }
  } catch {}
  return "msi.tailc58fc5.ts.net"
}

function Ensure-FirewallRule {
  $ruleName = "Forge JuLia Remote $Port"
  try {
    $existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    if (-not $existing) {
      New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort $Port -Profile Any -ErrorAction Stop | Out-Null
      Write-Log "Firewall rule created for TCP $Port"
    }
  } catch {
    Write-Log ("Firewall rule skip/fail (may need admin): {0}" -f $_.Exception.Message) "WARN"
  }
}

function Ensure-PowerHardening {
  Write-Log "Hardening power (no sleep/hibernate on AC; lid do-nothing when possible)"
  powercfg /change standby-timeout-ac 0 2>$null | Out-Null
  powercfg /change standby-timeout-dc 0 2>$null | Out-Null
  powercfg /change hibernate-timeout-ac 0 2>$null | Out-Null
  powercfg /change hibernate-timeout-dc 0 2>$null | Out-Null
  powercfg /change monitor-timeout-ac 0 2>$null | Out-Null
  powercfg /change disk-timeout-ac 0 2>$null | Out-Null
  powercfg /change disk-timeout-dc 0 2>$null | Out-Null

  powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_BUTTONS LIDACTION 0 2>$null | Out-Null
  powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_BUTTONS LIDACTION 0 2>$null | Out-Null
  powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION 0 2>$null | Out-Null
  powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_BUTTONS PBUTTONACTION 0 2>$null | Out-Null
  powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_SLEEP HYBRIDSLEEP 0 2>$null | Out-Null
  powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_SLEEP STANDBYIDLE 0 2>$null | Out-Null
  powercfg /SETACVALUEINDEX SCHEME_CURRENT SUB_SLEEP HIBERNATEIDLE 0 2>$null | Out-Null
  powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_SLEEP STANDBYIDLE 0 2>$null | Out-Null
  powercfg /SETDCVALUEINDEX SCHEME_CURRENT SUB_SLEEP HIBERNATEIDLE 0 2>$null | Out-Null
  powercfg /S SCHEME_CURRENT 2>$null | Out-Null
  try { powercfg /hibernate off 2>$null | Out-Null } catch {}
}

function Start-ApiIfNeeded {
  if ($NoApi) { return $true }
  if (Test-ApiHealthy) {
    Write-Log "API already healthy on $ApiBase"
    return $true
  }

  Write-Log "Starting Forge API (uvicorn) on :$ApiPort from $repoRoot"
  $stdout = Join-Path $logDir "forge.stdout.log"
  $stderr = Join-Path $logDir "forge.stderr.log"

  $env:JULIA_AUTH_MODE = "mock"
  $env:JULIA_DEV_MODE = "true"
  $env:JULIA_TRUSTED_DEV_EXECUTION = "1"
  $env:PYTHONUNBUFFERED = "1"

  $argList = @()
  foreach ($a in $PythonArgsPrefix) { $argList += $a }
  $argList += @("-m", "uvicorn", "dev.backend.main:app", "--host", "0.0.0.0", "--port", "$ApiPort", "--app-dir", $repoRoot)

  try {
    $p = Start-Process -FilePath $Python -ArgumentList $argList -WorkingDirectory $repoRoot -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
    Write-Log ("API process started pid={0}" -f $p.Id)
  } catch {
    Write-Log ("API start failed: {0}" -f $_.Exception.Message) "ERROR"
    return $false
  }

  $ok = $false
  for ($i = 0; $i -lt 90; $i++) {
    Start-Sleep -Seconds 2
    if (Test-ApiHealthy) { $ok = $true; break }
  }
  if ($ok) { Write-Log "API healthy" } else { Write-Log "API did not become healthy - check forge.stderr.log" "ERROR" }
  return $ok
}

function Start-RemoteIfNeeded {
  if (Test-RemoteHealthy) {
    Write-Log "Remote already healthy on :$Port"
    return $true
  }

  Write-Log "Starting Forge Remote bridge on :$Port"
  $stdout = Join-Path $logDir "remote.stdout.log"
  $stderr = Join-Path $logDir "remote.stderr.log"

  $env:FORGE_REMOTE_PORT = "$Port"
  $env:FORGE_REMOTE_ACCESS_KEY = $AccessKey
  $env:FORGE_API_BASE = $ApiBase
  $env:FORGE_REMOTE_PROJECT_ID = $ProjectId
  $env:FORGE_DEV_BYPASS = "developer"
  $env:FORGE_REMOTE_BIND = "0.0.0.0"

  try {
    $p = Start-Process -FilePath "node" -ArgumentList @("`"$here\server.mjs`"") -WorkingDirectory $here -WindowStyle Hidden -RedirectStandardOutput $stdout -RedirectStandardError $stderr -PassThru
    Write-Log ("Remote process started pid={0}" -f $p.Id)
  } catch {
    Write-Log ("Remote start failed: {0}" -f $_.Exception.Message) "ERROR"
    return $false
  }

  $ok = $false
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    if (Test-RemoteHealthy) { $ok = $true; break }
  }
  if ($ok) { Write-Log "Remote healthy" } else { Write-Log "Remote did not become healthy - check remote.stderr.log" "ERROR" }
  return $ok
}

function Get-HttpsFromText {
  param([string]$Text)
  if (-not $Text) { return $null }
  if ($Text -match 'https://[a-zA-Z0-9._:-]+') {
    return $Matches[0].TrimEnd("/")
  }
  return $null
}

function Ensure-TailscaleServe {
  if ($NoTunnel) { return $null }
  $ts = Find-TailscaleExe
  if (-not $ts) {
    Write-Log "Tailscale CLI not found" "WARN"
    return $null
  }

  try { & $ts status 2>$null | Out-Null } catch {}

  $publicUrl = $null
  try {
    $existing = (& $ts serve status 2>&1 | Out-String)
    $https = Get-HttpsFromText -Text $existing
    $needsServe = $false
    if ($existing -match "No serve config") { $needsServe = $true }
    if ($existing -match "error") { $needsServe = $true }
    if ([string]::IsNullOrWhiteSpace($existing)) { $needsServe = $true }
    if (-not $needsServe -and $https) {
      $publicUrl = $https + "/#access=$AccessKey"
      Write-Log "Tailscale serve already configured"
    } else {
      $out = (& $ts serve --bg --yes "http://127.0.0.1:$Port" 2>&1 | Out-String)
      Write-Log ("tailscale serve: {0}" -f $out.Trim())
      Start-Sleep -Seconds 1
      $status = (& $ts serve status 2>&1 | Out-String)
      Write-Log ("serve status: {0}" -f $status.Trim())
      $https2 = Get-HttpsFromText -Text $status
      if ($https2) { $publicUrl = $https2 + "/#access=$AccessKey" }
    }
  } catch {
    Write-Log ("tailscale serve failed: {0}" -f $_.Exception.Message) "WARN"
  }

  if (-not $publicUrl) {
    try {
      $fout = (& $ts funnel --bg --yes "http://127.0.0.1:$Port" 2>&1 | Out-String)
      Write-Log ("tailscale funnel: {0}" -f $fout.Trim())
      Start-Sleep -Seconds 1
      $fstatus = (& $ts funnel status 2>&1 | Out-String)
      $https3 = Get-HttpsFromText -Text $fstatus
      if ($https3) { $publicUrl = $https3 + "/#access=$AccessKey" }
    } catch {
      Write-Log ("funnel not available: {0}" -f $_.Exception.Message) "WARN"
    }
  }

  return $publicUrl
}

function Write-StateLinks {
  param([string]$ServeUrl)

  $tsIp = Get-TailscaleIpv4
  $magic = Get-TailscaleMagicDns
  $local = "http://127.0.0.1:$Port/#access=$AccessKey"
  $tailscaleIp = $null
  $tailscaleDns = $null
  if ($tsIp) { $tailscaleIp = "http://${tsIp}:$Port/#access=$AccessKey" }
  if ($magic) { $tailscaleDns = "http://${magic}:$Port/#access=$AccessKey" }

  $apiOk = Test-ApiHealthy
  $remoteOk = Test-RemoteHealthy

  $phonePrimary = $local
  if ($ServeUrl) { $phonePrimary = $ServeUrl }
  elseif ($tailscaleIp) { $phonePrimary = $tailscaleIp }

  $stateObj = @{
    time          = (Get-Date -Format o)
    api_ok        = $apiOk
    remote_ok     = $remoteOk
    api           = $ApiBase
    port          = $Port
    key           = $AccessKey
    project_id    = $ProjectId
    local         = $local
    tailscale_ip  = $tailscaleIp
    tailscale_dns = $tailscaleDns
    serve         = $ServeUrl
    phone_primary = $phonePrimary
  }

  ($stateObj | ConvertTo-Json -Depth 4) | Set-Content -Path $statePath -Encoding utf8

  $linkLines = @(
    "local=$local"
    "tailscale=$tailscaleIp"
    "magicdns=$tailscaleDns"
    "public=$ServeUrl"
    "key=$AccessKey"
    "api_ok=$apiOk"
    "remote_ok=$remoteOk"
    ("time={0}" -f $stateObj.time)
  )
  $linkLines | Set-Content -Path (Join-Path $logDir "last-link.txt") -Encoding utf8
  return $stateObj
}

function Show-Status {
  $apiOk = Test-ApiHealthy
  $remoteOk = Test-RemoteHealthy
  $tsIp = Get-TailscaleIpv4
  $magic = Get-TailscaleMagicDns
  $apiLabel = "DOWN"
  $remoteLabel = "DOWN"
  if ($apiOk) { $apiLabel = "UP" }
  if ($remoteOk) { $remoteLabel = "UP" }

  Write-Host ""
  Write-Host "======== Forge JuLia Always-On STATUS ========"
  Write-Host ("API     :{0}  {1}" -f $ApiPort, $apiLabel)
  Write-Host ("Remote  :{0}  {1}" -f $Port, $remoteLabel)
  if ($tsIp) { Write-Host ("Tailscale IP : {0}" -f $tsIp) } else { Write-Host "Tailscale IP : n/a" }
  Write-Host ("MagicDNS     : {0}" -f $magic)
  Write-Host ("Access key   : {0}" -f $AccessKey)
  Write-Host ""
  Write-Host "PHONE LINKS (install Tailscale on phone, same account):"
  if ($tsIp) {
    Write-Host ("  http://{0}:{1}/#access={2}" -f $tsIp, $Port, $AccessKey)
  }
  Write-Host ("  http://{0}:{1}/#access={2}" -f $magic, $Port, $AccessKey)
  if (Test-Path $statePath) {
    try {
      $state = Get-Content $statePath -Raw | ConvertFrom-Json
      if ($state.serve) { Write-Host ("  SERVE/FUNNEL: {0}" -f $state.serve) }
    } catch {}
  }
  Write-Host ("  LOCAL: http://127.0.0.1:{0}/#access={1}" -f $Port, $AccessKey)
  Write-Host ""
  Write-Host ("Logs: {0}" -f $logDir)
  Write-Host "=============================================="
}

function Install-ScheduledTasks {
  $ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
  $script = Join-Path $here "always_on.ps1"
  $watchArgs = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -Mode watch"
  $keepaliveArgs = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -Mode start"

  Unregister-ScheduledTask -TaskName $TaskWatch -Confirm:$false -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $TaskKeepalive -Confirm:$false -ErrorAction SilentlyContinue

  $actionWatch = New-ScheduledTaskAction -Execute $ps -Argument $watchArgs -WorkingDirectory $here
  $triggerLogon = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
  try { $triggerLogon.Delay = "PT45S" } catch {}

  $settingsWatch = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
  try {
    $settingsWatch.DisallowStartIfOnBatteries = $false
    $settingsWatch.StopIfGoingOnBatteries = $false
  } catch {}

  Register-ScheduledTask -TaskName $TaskWatch -Action $actionWatch -Trigger $triggerLogon -Settings $settingsWatch -Description "Forge JuLia remote always-on watchdog" -User $env:USERNAME -RunLevel Limited -Force | Out-Null
  Write-Log "Scheduled task installed: $TaskWatch (At logon)"

  $actionKeep = New-ScheduledTaskAction -Execute $ps -Argument $keepaliveArgs -WorkingDirectory $here
  $triggerKeep = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 3) -RepetitionDuration (New-TimeSpan -Days 9999)
  $settingsKeep = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -MultipleInstances IgnoreNew
  Register-ScheduledTask -TaskName $TaskKeepalive -Action $actionKeep -Trigger $triggerKeep -Settings $settingsKeep -Description "Forge JuLia remote keepalive every 3 min" -User $env:USERNAME -RunLevel Limited -Force | Out-Null
  Write-Log "Scheduled task installed: $TaskKeepalive (every 3 min)"

  $startup = [Environment]::GetFolderPath("Startup")
  $cmdPath = Join-Path $startup $StartupName
  $cmd = '@echo off' + [Environment]::NewLine + 'start "" /min "' + $ps + '" -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "' + $script + '" -Mode watch' + [Environment]::NewLine
  Set-Content -Path $cmdPath -Value $cmd -Encoding ASCII
  Write-Log "Startup entry: $cmdPath"
}

function Uninstall-AlwaysOn {
  Unregister-ScheduledTask -TaskName $TaskWatch -Confirm:$false -ErrorAction SilentlyContinue
  Unregister-ScheduledTask -TaskName $TaskKeepalive -Confirm:$false -ErrorAction SilentlyContinue
  $startup = [Environment]::GetFolderPath("Startup")
  $cmdPath = Join-Path $startup $StartupName
  if (Test-Path $cmdPath) { Remove-Item $cmdPath -Force }
  Write-Log "Uninstalled scheduled tasks and startup entry"
}

function Stop-OwnedProcesses {
  Get-CimInstance Win32_Process -Filter "Name='node.exe'" -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and ($_.CommandLine -like "*server.mjs*") -and ($_.CommandLine -like "*remote*")
  } | ForEach-Object {
    Write-Log ("Stopping remote node pid={0}" -f $_.ProcessId)
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }

  Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -and ($_.CommandLine -like "*uvicorn*") -and ($_.CommandLine -like "*dev.backend.main:app*") -and (($_.CommandLine -like "*JuLia*") -or ($_.CommandLine -like "*$repoRoot*"))
  } | ForEach-Object {
    Write-Log ("Stopping API pid={0}" -f $_.ProcessId)
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }

  if (Test-Path $pidPath) { Remove-Item $pidPath -Force -ErrorAction SilentlyContinue }
}

function Ensure-SingleWatchInstance {
  if (Test-Path $pidPath) {
    try {
      $old = [int]((Get-Content $pidPath -Raw).Trim())
      $proc = Get-Process -Id $old -ErrorAction SilentlyContinue
      if ($proc -and $proc.Id -ne $PID) {
        return $false
      }
    } catch {}
  }
  Set-Content -Path $pidPath -Value $PID -Encoding ascii
  return $true
}

function Invoke-EnsureOnce {
  Ensure-PowerHardening
  Ensure-FirewallRule
  $apiOk = Start-ApiIfNeeded
  $remoteOk = Start-RemoteIfNeeded
  $serve = Ensure-TailscaleServe
  $state = Write-StateLinks -ServeUrl $serve
  return @{ api = $apiOk; remote = $remoteOk; state = $state }
}

function Invoke-WatchLoop {
  if (-not (Ensure-SingleWatchInstance)) {
    Write-Log "Another always_on watch is already running - exiting this instance"
    return
  }

  Write-Log ("Watch loop started (poll={0}s) pid={1}" -f $PollSeconds, $PID)
  $null = Invoke-EnsureOnce
  Show-Status

  while ($true) {
    try {
      if (-not (Test-ApiHealthy)) {
        Write-Log "API down - restarting" "WARN"
        Start-ApiIfNeeded | Out-Null
      }
      if (-not (Test-RemoteHealthy)) {
        Write-Log "Remote down - restarting" "WARN"
        Start-RemoteIfNeeded | Out-Null
      }

      $ts = Find-TailscaleExe
      $serveUrl = $null
      if ($ts -and (-not $NoTunnel)) {
        $st = (& $ts serve status 2>&1 | Out-String)
        if ($st -match "No serve config") {
          Write-Log "Tailscale serve missing - re-applying" "WARN"
          $serveUrl = Ensure-TailscaleServe
        } else {
          $https = Get-HttpsFromText -Text $st
          if ($https) { $serveUrl = $https + "/#access=$AccessKey" }
        }
      }
      Write-StateLinks -ServeUrl $serveUrl | Out-Null
    } catch {
      Write-Log ("Watch iteration error: {0}" -f $_.Exception.Message) "ERROR"
    }
    Start-Sleep -Seconds $PollSeconds
  }
}

switch ($Mode) {
  "harden" {
    Ensure-PowerHardening
    Ensure-FirewallRule
    Write-Log "Harden complete"
  }
  "status" {
    Show-Status
  }
  "stop" {
    Stop-OwnedProcesses
    Write-Log "Stopped owned API/remote processes"
  }
  "uninstall" {
    Uninstall-AlwaysOn
    Write-Host "Uninstalled. (Processes still running until you -Mode stop)"
  }
  "install" {
    Ensure-PowerHardening
    Ensure-FirewallRule
    Install-ScheduledTasks
    $ps = Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe"
    $script = Join-Path $here "always_on.ps1"
    Start-Process -FilePath $ps -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", $script, "-Mode", "watch") -WindowStyle Hidden | Out-Null
    Start-Sleep -Seconds 10
    $null = Invoke-EnsureOnce
    Show-Status
    Write-Host ""
    Write-Host "INSTALLED. Watchdog auto-starts on Windows logon + every 3 min keepalive."
    Write-Host ""
    Write-Host "CRITICAL for power-cut recovery:"
    Write-Host ("  Windows must boot and auto-login as {0}." -f $env:USERNAME)
    Write-Host "  If lock screen blocks after reboot, nothing user-level starts."
    Write-Host "  Optional: netplwiz -> uncheck Users must enter a user name and password"
    Write-Host "  Leave laptop plugged in + Wi-Fi auto-connect."
    Write-Host ""
    Write-Host "On phone: Tailscale app, same account, open the phone link above."
  }
  "start" {
    $null = Invoke-EnsureOnce
    Show-Status
  }
  "watch" {
    Invoke-WatchLoop
  }
}

# Forge Remote launcher
# Starts the phone chat bridge (JuLia-locked) and prints a private link.
# Prefers Tailscale Serve; falls back to Cloudflare quick tunnel if available.

param(
  [int]$Port = 8790,
  [string]$AccessCode = "",
  [string]$ForgeBase = "http://127.0.0.1:8000",
  [string]$ProjectId = "63d60f63-a1e1-4998-bb0e-324ab8a921a1",
  [switch]$NoTunnel
)

$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not $AccessCode) {
  $chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
  $AccessCode = -join ((1..28) | ForEach-Object { $chars[(Get-Random -Maximum $chars.Length)] })
}

function Test-PortOpen([int]$p) {
  try {
    Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$p/health" -TimeoutSec 1 | Out-Null
    return $true
  } catch {
    return $false
  }
}

function Find-Tailscale {
  $candidates = @(
    "tailscale",
    "$env:ProgramFiles\Tailscale\tailscale.exe",
    "${env:ProgramFiles(x86)}\Tailscale\tailscale.exe",
    "$env:LOCALAPPDATA\Tailscale\tailscale.exe"
  )
  foreach ($c in $candidates) {
    try {
      if ($c -eq "tailscale") {
        $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
      } elseif (Test-Path $c) {
        return $c
      }
    } catch {}
  }
  return $null
}

# Ensure Forge backend is up
try {
  $null = Invoke-WebRequest -UseBasicParsing -Uri "$ForgeBase/docs" -TimeoutSec 3
} catch {
  Write-Host "WARNING: Forge backend not reachable at $ForgeBase"
  Write-Host "Start JuLia/Forge first (uvicorn on :8000), then re-run this."
}

$env:FORGE_REMOTE_PORT = "$Port"
$env:FORGE_REMOTE_ACCESS_KEY = $AccessCode
$env:FORGE_API_BASE = $ForgeBase
$env:FORGE_REMOTE_PROJECT_ID = $ProjectId
$env:FORGE_DEV_BYPASS = "developer"

if (-not (Test-PortOpen $Port)) {
  Write-Host "Starting Forge Remote on port $Port..."
  $logDir = Join-Path $here "logs"
  New-Item -ItemType Directory -Force -Path $logDir | Out-Null
  $stdout = Join-Path $logDir "remote.stdout.log"
  $stderr = Join-Path $logDir "remote.stderr.log"
  Start-Process -FilePath "node" `
    -ArgumentList "`"$here\server.mjs`"" `
    -WorkingDirectory $here `
    -WindowStyle Hidden `
    -RedirectStandardOutput $stdout `
    -RedirectStandardError $stderr | Out-Null

  $ready = $false
  for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 250
    if (Test-PortOpen $Port) { $ready = $true; break }
  }
  if (-not $ready) {
    throw "Forge Remote did not start on port $Port. Check logs in $logDir"
  }
} else {
  Write-Host "Forge Remote already listening on port $Port"
}

$localUrl = "http://127.0.0.1:$Port/#access=$AccessCode"
Write-Host ""
Write-Host "========================================"
Write-Host " Forge Remote is running"
Write-Host " Local:  $localUrl"
Write-Host " Key:    $AccessCode"
Write-Host " Project JuLia locked ($ProjectId)"
Write-Host "========================================"

$publicUrl = $null

if (-not $NoTunnel) {
  $ts = Find-Tailscale
  if ($ts) {
    Write-Host ""
    Write-Host "Configuring Tailscale Serve..."
    try {
      & $ts serve --bg --yes "http://127.0.0.1:$Port" 2>&1 | Out-Host
      Start-Sleep -Seconds 1
      $status = & $ts serve status 2>&1 | Out-String
      Write-Host $status
      # Try to extract https URL
      if ($status -match 'https://[^\s"]+') {
        $base = $Matches[0].TrimEnd("/")
        $publicUrl = "$base/#access=$AccessCode"
      } else {
        $ip = (& $ts ip -4 2>$null | Select-Object -First 1)
        if ($ip) {
          $publicUrl = "http://${ip}:$Port/#access=$AccessCode"
          Write-Host "Tailscale IP fallback: $publicUrl"
          Write-Host "(Use Tailscale Serve/Funnel for HTTPS if needed: tailscale serve --bg http://127.0.0.1:$Port)"
        }
      }
    } catch {
      Write-Host "Tailscale serve failed: $($_.Exception.Message)"
    }
  } else {
    Write-Host ""
    Write-Host "Tailscale CLI not found. Install Tailscale and login, then re-run."
    Write-Host "Falling back to Cloudflare quick tunnel if available..."
  }

  if (-not $publicUrl) {
    $npx = Get-Command npx -ErrorAction SilentlyContinue
    if ($npx) {
      Write-Host "Starting Cloudflare quick tunnel..."
      $logDir = Join-Path $here "logs"
      New-Item -ItemType Directory -Force -Path $logDir | Out-Null
      $tlog = Join-Path $logDir "tunnel.stdout.log"
      $terr = Join-Path $logDir "tunnel.stderr.log"
      "" | Set-Content $tlog
      "" | Set-Content $terr
      # npx is a PowerShell shim; launch via cmd so Start-Process works on Windows
      Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c","npx --yes wrangler tunnel quick-start http://127.0.0.1:$Port > `"$tlog`" 2> `"$terr`"" `
        -WorkingDirectory $here `
        -WindowStyle Hidden | Out-Null

      for ($i = 0; $i -lt 80; $i++) {
        Start-Sleep -Milliseconds 500
        $combined = ""
        if (Test-Path $tlog) { $combined += Get-Content $tlog -Raw -ErrorAction SilentlyContinue }
        if (Test-Path $terr) { $combined += Get-Content $terr -Raw -ErrorAction SilentlyContinue }
        if ($combined -match 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com') {
          $base = $Matches[0]
          $publicUrl = "$base/#access=$AccessCode"
          break
        }
      }
      if (-not $publicUrl) {
        Write-Host "Cloudflare tunnel did not print a URL yet. Check $tlog / $terr"
      }
    }
  }
}

Write-Host ""
if ($publicUrl) {
  Write-Host "PHONE LINK:"
  Write-Host $publicUrl
  Write-Host ""
  Write-Host "(Laptop must stay awake. Access key is required.)"
  try {
    Set-Clipboard -Value $publicUrl
    Write-Host "Copied to clipboard."
  } catch {}
} else {
  Write-Host "No public tunnel yet. On phone open Tailscale network and use:"
  Write-Host $localUrl
  Write-Host "Or install Tailscale, login, then: tailscale serve --bg http://127.0.0.1:$Port"
}

# Persist last link for convenience
$statePath = Join-Path $here "logs\last-link.txt"
@(
  "local=$localUrl"
  "public=$publicUrl"
  "key=$AccessCode"
  "port=$Port"
  "time=$(Get-Date -Format o)"
) | Set-Content -Path $statePath -Encoding utf8

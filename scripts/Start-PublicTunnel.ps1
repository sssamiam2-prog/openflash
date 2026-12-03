# Expose local OpenFlash (port 8080) via Cloudflare quick tunnel so Light Scout
# works from any network. OBD stays plugged into THIS PC.
#
# Requires: cloudflared (winget install Cloudflare.cloudflared)
# Usage:    .\scripts\Start-PublicTunnel.ps1
# Optional: .\scripts\Start-PublicTunnel.ps1 -Port 8080

param(
  [int]$Port = 8080,
  [string]$LocalApi = "http://127.0.0.1:8080"
)

$ErrorActionPreference = "Stop"

function Find-Cloudflared {
  $cmd = Get-Command cloudflared -ErrorAction SilentlyContinue
  if ($cmd) { return $cmd.Source }
  $candidates = @(
    "$env:LOCALAPPDATA\Microsoft\WinGet\Links\cloudflared.exe",
    "$env:ProgramFiles\cloudflared\cloudflared.exe",
    "$env:LOCALAPPDATA\cloudflared\cloudflared.exe"
  )
  foreach ($p in $candidates) {
    if (Test-Path $p) { return $p }
  }
  return $null
}

$cf = Find-Cloudflared
if (-not $cf) {
  Write-Host "cloudflared not found." -ForegroundColor Yellow
  Write-Host "Install with:  winget install Cloudflare.cloudflared" -ForegroundColor Cyan
  Write-Host "Then re-run this script." -ForegroundColor Cyan
  exit 1
}

# Confirm local OpenFlash is up
try {
  $null = Invoke-WebRequest -Uri "$LocalApi/healthz" -UseBasicParsing -TimeoutSec 3
} catch {
  Write-Host "OpenFlash is not reachable at $LocalApi" -ForegroundColor Red
  Write-Host "Start it first (Start-OpenFlash.bat), then run this tunnel." -ForegroundColor Yellow
  exit 1
}

Write-Host "Starting Cloudflare quick tunnel → http://127.0.0.1:$Port" -ForegroundColor Green
Write-Host "Leave this window open while using Light Scout off Wi-Fi." -ForegroundColor Green
Write-Host ""

$psi = New-Object System.Diagnostics.ProcessStartInfo
$psi.FileName = $cf
$psi.Arguments = "tunnel --url http://127.0.0.1:$Port"
$psi.RedirectStandardError = $true
$psi.RedirectStandardOutput = $true
$psi.UseShellExecute = $false
$psi.CreateNoWindow = $true
$proc = New-Object System.Diagnostics.Process
$proc.StartInfo = $psi
[void]$proc.Start()

$publicUrl = $null
$deadline = (Get-Date).AddMinutes(2)

while (-not $proc.HasExited -and (Get-Date) -lt $deadline) {
  Start-Sleep -Milliseconds 400
  while (-not $proc.StandardError.EndOfStream) {
    $line = $proc.StandardError.ReadLine()
    if ($line) {
      Write-Host $line
      if (-not $publicUrl -and $line -match 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com') {
        $publicUrl = $Matches[0].TrimEnd('/')
      }
    }
  }
  while (-not $proc.StandardOutput.EndOfStream) {
    $line = $proc.StandardOutput.ReadLine()
    if ($line) {
      Write-Host $line
      if (-not $publicUrl -and $line -match 'https://[a-zA-Z0-9.-]+\.trycloudflare\.com') {
        $publicUrl = $Matches[0].TrimEnd('/')
      }
    }
  }
  if ($publicUrl) { break }
}

if (-not $publicUrl) {
  Write-Host "Could not detect trycloudflare.com URL yet — watch the log above." -ForegroundColor Yellow
} else {
  Write-Host ""
  Write-Host "Public Scout URL:" -ForegroundColor Green
  Write-Host "  $publicUrl/m#scout" -ForegroundColor Cyan
  try {
    $body = @{ url = $publicUrl } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "$LocalApi/api/host/public-base" -ContentType "application/json" -Body $body | Out-Null
    Write-Host "Registered with OpenFlash — refresh the desktop QR code." -ForegroundColor Green
  } catch {
    Write-Host "Tunnel is up, but could not POST public URL to OpenFlash: $_" -ForegroundColor Yellow
    Write-Host "Paste this into the desktop Public access box: $publicUrl" -ForegroundColor Yellow
  }
}

Write-Host ""
Write-Host "Press Ctrl+C to stop the tunnel." -ForegroundColor DarkGray
try {
  $proc.WaitForExit()
} finally {
  if (-not $proc.HasExited) { $proc.Kill() }
  try {
    $clear = @{ url = "" } | ConvertTo-Json
    Invoke-RestMethod -Method Post -Uri "$LocalApi/api/host/public-base" -ContentType "application/json" -Body $clear | Out-Null
  } catch {}
}

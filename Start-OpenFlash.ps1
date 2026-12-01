# OpenFlash local launcher — USB/BT OBD on this PC, phone UI over Wi-Fi
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "OpenFlash — preparing local host..." -ForegroundColor Cyan

if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
  Write-Host "Creating .venv..."
  python -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install -q -r requirements.txt

# Local use: no password gate unless you set OPENFLASH_ACCESS_PASSWORD
if (-not $env:OPENFLASH_ACCESS_PASSWORD) {
  $env:OPENFLASH_ACCESS_PASSWORD = ""
}
$env:OPENFLASH_HOST = "0.0.0.0"
$env:OPENFLASH_PORT = "8080"

# Show LAN URLs for phone
$ips = @()
Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
  Where-Object { $_.IPAddress -notlike "127.*" -and $_.PrefixOrigin -ne "WellKnown" } |
  ForEach-Object { $ips += $_.IPAddress }
if (-not $ips.Count) { $ips = @("127.0.0.1") }

Write-Host ""
Write-Host "Desktop:  http://127.0.0.1:8080/" -ForegroundColor Green
foreach ($ip in $ips) {
  Write-Host ("Phone:    http://{0}:8080/m" -f $ip) -ForegroundColor Green
}
Write-Host ""
Write-Host "1) Pair BT OBD in Windows (or plug USB)" -ForegroundColor Yellow
Write-Host "2) Refresh ports → Connect → Start monitor" -ForegroundColor Yellow
Write-Host "3) On phone (same Wi-Fi), open the Phone URL above" -ForegroundColor Yellow
Write-Host ""

Start-Process "http://127.0.0.1:8080/"
& .\.venv\Scripts\python.exe -m openflash --host 0.0.0.0 --port 8080

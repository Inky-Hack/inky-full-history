# LEGACY / OPTIONAL: Windows only. The demo runs on the MacBook: use scripts/setup.sh and scripts/run.sh.
# Kept for running Inky on a Windows (AMD Ryzen AI) laptop; not maintained for the demo.
#
# Start Inky on the demo laptop: server and watcher in two windows, then print the phone URL.
#
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1          # normal timings
#   powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo    # demo timings (3-min Pomodoro)
#
# The two windows are titled "Inky server" and "Inky watcher", so the watcher ignores them
# (two polls on any Inky window posts one "away" event, which the server counts as neutral).
# Close a window (or Ctrl+C in it) to stop that part.
# Local URLs use 127.0.0.1, not localhost: Windows tries ::1 first for "localhost", and the
# IPv4-only server makes every new connection wait 1-2 s.
param(
    [int]$Port = 8000,
    [switch]$Demo,
    [switch]$NoWatcher,
    [switch]$NoBrowser
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) { throw "No .venv. Run scripts\setup.ps1 first." }

# Already running? Don't start a second server on the same port.
$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) {
    Write-Host "Port $Port is already in use (PID $($busy[0].OwningProcess)). Reusing it." -ForegroundColor Yellow
} else {
    $demoEnv = if ($Demo) { "`$env:GREMLIN_DEMO='1'; " } else { "" }
    $cmd = "`$Host.UI.RawUI.WindowTitle='Inky server'; Set-Location '$Root'; $demoEnv& '$Py' -m uvicorn server.main:app --host 0.0.0.0 --port $Port"
    Start-Process powershell -ArgumentList "-NoExit", "-NoProfile", "-Command", $cmd | Out-Null
}

# Wait for /ping (up to 30 s).
$up = $false
for ($i = 0; $i -lt 60; $i++) {
    try { Invoke-RestMethod "http://127.0.0.1:$Port/ping" -TimeoutSec 1 | Out-Null; $up = $true; break }
    catch { Start-Sleep -Milliseconds 500 }
}
if (-not $up) { Write-Host "Server did not answer /ping in 30 s. Check the 'Inky server' window." -ForegroundColor Red; exit 1 }
Write-Host "Server up on port $Port." -ForegroundColor Green

if ($Demo) {
    Invoke-RestMethod -Method Post "http://127.0.0.1:$Port/demo?on=1" | Out-Null
    Write-Host "Demo timings on."
}

if (-not $NoWatcher) {
    $cmd = "`$Host.UI.RawUI.WindowTitle='Inky watcher'; Set-Location '$Root'; & '$Py' watcher\laptop.py --server http://127.0.0.1:$Port"
    Start-Process powershell -ArgumentList "-NoExit", "-NoProfile", "-Command", $cmd | Out-Null
    Write-Host "Watcher started."
}

if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$Port/" }

# Addresses the phone can use.
$ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
    Where-Object { $_.IPAddress -notlike "127.*" -and $_.IPAddress -notlike "169.254.*" } |
    Sort-Object { if ($_.IPAddress -eq "192.168.137.1") { 0 } else { 1 } }
Write-Host "`nPhone URLs (put the right one in the Shortcuts):" -ForegroundColor Cyan
foreach ($ip in $ips) {
    $note = ""
    if ($ip.IPAddress -eq "192.168.137.1") { $note = "  <- laptop Mobile hotspot" }
    if ($ip.IPAddress -like "172.20.10.*") { $note = "  <- iPhone Personal Hotspot" }
    "{0,-30} http://{1}:{2}/ping{3}" -f $ip.InterfaceAlias, $ip.IPAddress, $Port, $note | Write-Host
}
if (-not (Get-NetFirewallRule -DisplayName "Inky", "Gremlin" -ErrorAction SilentlyContinue)) {
    Write-Host "`nNo 'Inky' firewall rule: the phone will not get through. Run scripts\setup.ps1 as admin." -ForegroundColor Yellow
}
Write-Host "`nRehearse without a phone:  .venv\Scripts\python watcher\replay.py phone TikTok --server http://127.0.0.1:$Port"

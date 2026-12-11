# LEGACY / OPTIONAL: Windows only. The demo runs on the MacBook: use scripts/setup.sh and scripts/run.sh.
# Kept for running Inky on a Windows (AMD Ryzen AI) laptop; not maintained for the demo.
#
# Inky one-time setup on the demo laptop (Windows, AMD Ryzen AI).
#
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1              # everything
#   powershell -ExecutionPolicy Bypass -File scripts\setup.ps1 -SkipModels  # Python only
#
# Run it from an ADMIN PowerShell to also add the firewall rule (the phone needs it).
# Safe to run twice: every step checks before it changes anything.
param(
    [switch]$SkipModels,
    [switch]$SkipFirewall,
    [int]$Port = 8000
)
$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root

function Step($msg) { Write-Host "`n== $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "   ok: $msg" -ForegroundColor Green }
function Warn($msg) { Write-Host "   !! $msg" -ForegroundColor Yellow }

# --- 1. Python venv + packages ------------------------------------------------------
Step "Python environment (.venv)"
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv }
    else { python -m venv .venv }
    if ($LASTEXITCODE -ne 0) { throw "Could not create .venv. Install Python 3.11+ from python.org first." }
}
& $Py -m pip install --upgrade pip --quiet
& $Py -m pip install -r requirements.txt --quiet
if ($LASTEXITCODE -ne 0) { throw "pip install failed" }
& $Py -c "import fastapi, uvicorn, httpx, psutil, win32gui; print('   imports ok')"
if ($LASTEXITCODE -ne 0) { throw "Python packages did not import" }
Ok ".venv ready"

# --- 2. Lemonade models (PLAN setup step 1) -------------------------------------------
if (-not $SkipModels) {
    Step "Lemonade models"
    $Lem = Get-Command lemonade, lemonade-server -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($Lem) {
        foreach ($m in @("Qwen3.5-4B-GGUF", "Whisper-Base", "kokoro-v1")) {
            Write-Host "   pulling $m ..."
            & $Lem.Source pull $m
            if ($LASTEXITCODE -ne 0) { Warn "pull $m failed (exit $LASTEXITCODE)" }
        }
        # Not optional: with 1 model per type, the judge and the roast writer unload each other.
        & $Lem.Source config set max_loaded_models=2
        if ($LASTEXITCODE -ne 0) { Warn "could not set max_loaded_models=2" } else { Ok "max_loaded_models=2" }
        & $Lem.Source status
    } else {
        Warn "'lemonade' is not on PATH. Install AMD Lemonade, then rerun this script."
    }

    Step "Lemonade smoke test"
    $body = '{"model":"Qwen3.5-4B-GGUF","messages":[{"role":"user","content":"Say hi in five words"}],"enable_thinking":false,"max_tokens":20}'
    $tmp = Join-Path $env:TEMP "inky-smoke.json"
    Set-Content -Path $tmp -Value $body -Encoding ascii
    # 127.0.0.1 first (what the server uses); localhost only as a fallback, see server/config.py.
    curl.exe -s -m 60 http://127.0.0.1:13305/api/v1/chat/completions -H "Content-Type: application/json" --data-binary "@$tmp"
    if ($LASTEXITCODE -eq 0) {
        Write-Host "" ; Ok "chat answered on 127.0.0.1"
    } else {
        curl.exe -s -m 60 http://localhost:13305/api/v1/chat/completions -H "Content-Type: application/json" --data-binary "@$tmp"
        if ($LASTEXITCODE -ne 0) {
            Warn "Lemonade did not answer on :13305 (is it running?)"
        } else {
            Write-Host ""
            Ok "chat answered on localhost only (Lemonade is on IPv6 ::1). The server switches to it on the first call;"
            Write-Host "   to skip that first refused try:  `$env:GREMLIN_LEMONADE_URL='http://localhost:13305/api/v1'"
        }
    }
}

# --- 3. Firewall rule so the phone can reach the server --------------------------------
if (-not $SkipFirewall) {
    Step "Firewall rule for port $Port"
    $admin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    $rule = Get-NetFirewallRule -DisplayName "Inky", "Gremlin" -ErrorAction SilentlyContinue
    if ($rule) {
        Ok "firewall rule already exists"
    } elseif ($admin) {
        New-NetFirewallRule -DisplayName "Inky" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Any | Out-Null
        Ok "rule 'Inky' added (TCP $Port inbound, all profiles)"
    } else {
        Warn "Not admin, so no firewall rule. In an admin PowerShell run:"
        Write-Host "   New-NetFirewallRule -DisplayName `"Inky`" -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow -Profile Any"
    }
}

Step "Done. Start everything with:  powershell -ExecutionPolicy Bypass -File scripts\run.ps1 -Demo"

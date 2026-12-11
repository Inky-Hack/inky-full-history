# Prove Inky's AI stays on this laptop, without trusting Inky's own code.
# Lists every established TCP connection of the Inky server (whatever listens on -Port) and of the
# model servers (Lemonade, llama-server, FastFlowLM, Whisper, Kokoro), sorts each by where the other
# end is (loopback, LAN, internet), and exits 1 if anything talks to the internet.
#
#   powershell -ExecutionPolicy Bypass -File scripts\prove_offline.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\prove_offline.ps1 -Watch     # refresh every 2 s
param([int]$Port = 8000, [switch]$Watch)

function Get-Where([string]$ip) {
    $ip = ($ip -split '%')[0]
    $a = $null
    if (-not [System.Net.IPAddress]::TryParse($ip, [ref]$a)) { return 'internet' }
    if ($a.IsIPv4MappedToIPv6) { $a = $a.MapToIPv4() }
    if ([System.Net.IPAddress]::IsLoopback($a)) { return 'loopback' }
    $b = $a.GetAddressBytes()
    if ($a.AddressFamily -eq 'InterNetwork') {
        if ($b[0] -eq 10) { return 'lan' }
        if ($b[0] -eq 172 -and $b[1] -ge 16 -and $b[1] -le 31) { return 'lan' }
        if ($b[0] -eq 192 -and $b[1] -eq 168) { return 'lan' }
        if ($b[0] -eq 169 -and $b[1] -eq 254) { return 'lan' }
        return 'internet'
    }
    if ($a.IsIPv6LinkLocal -or (($b[0] -band 0xFE) -eq 0xFC)) { return 'lan' }   # fe80::/10, fc00::/7
    return 'internet'
}

function Invoke-Check {
    $pids = @()
    $pids += Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess
    $pids += Get-Process -ErrorAction SilentlyContinue |
        Where-Object { $_.ProcessName -match '^(lemonade|llama-server|flm|whisper|kokoro)' } |
        Select-Object -ExpandProperty Id
    $pids = @($pids | Where-Object { $_ } | Sort-Object -Unique)
    if (-not $pids) {
        Write-Host "Nothing found: is Inky running on port $Port, and Lemonade started?" -ForegroundColor Yellow
        return 2
    }
    $names = $pids | ForEach-Object { (Get-Process -Id $_ -ErrorAction SilentlyContinue).ProcessName }
    $rows = Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue |
        Where-Object { $pids -contains $_.OwningProcess } |
        ForEach-Object {
            [pscustomobject]@{
                Process = (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName
                Remote  = "$($_.RemoteAddress):$($_.RemotePort)"
                Where   = Get-Where $_.RemoteAddress
            }
        }
    Write-Host ("Watching: " + (($names | Sort-Object -Unique) -join ', '))
    if ($rows) { $rows | Sort-Object Where, Process | Format-Table -AutoSize | Out-String | Write-Host }
    $net = @($rows | Where-Object Where -eq 'internet').Count
    $loop = @($rows | Where-Object Where -eq 'loopback').Count
    $lan = @($rows | Where-Object Where -eq 'lan').Count
    if ($net -eq 0) {
        Write-Host "PASS: 0 connections to the internet ($loop loopback, $lan on the local network)." -ForegroundColor Green
        return 0
    }
    Write-Host "FAIL: $net connection(s) to the internet." -ForegroundColor Red
    return 1
}

if ($Watch) {
    while ($true) { Clear-Host; Write-Host (Get-Date -Format 'HH:mm:ss'); [void](Invoke-Check); Start-Sleep -Seconds 2 }
}
exit (Invoke-Check)

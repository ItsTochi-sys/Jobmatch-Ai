<#
Start-PublicDemo.ps1
Runs JobMatch AI on this PC and shares it through Tailscale Funnel, then
checks from the public internet that the link really works.
The public link works only while this window stays open.
Press Ctrl+C (or close the window) to take the link offline.

Safe to run right after starting the PC: it waits for Tailscale and Ollama,
and cleans up anything left over from a session that did not stop cleanly.

One-time setup: see "Sharing the app" in README_SHARING.md.
#>

$ErrorActionPreference = "Stop"
$ProjectDir = $PSScriptRoot
$AppPort = 8502   # the local-only copy uses 8501; the shared copy always uses 8502
$OllamaUrl = "http://127.0.0.1:12000/api/tags"
$Tailscale = "C:\Program Files\Tailscale\tailscale.exe"
$Curl = Join-Path $env:SystemRoot "System32\curl.exe"
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$SecretsFile = Join-Path $ProjectDir ".streamlit\secrets.toml"

function Fail($message) {
    Write-Host ""
    Write-Host "NOT STARTED: $message" -ForegroundColor Red
    Write-Host ""
    exit 1
}

function Step($message) { Write-Host $message -ForegroundColor Cyan }

# Wait up to $seconds for $test to return $true, printing a dot every 2 seconds.
function Wait-Until([scriptblock]$test, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        if (& $test) { Write-Host ""; return $true }
        Write-Host "." -NoNewline
        Start-Sleep -Seconds 2
    }
    Write-Host ""
    return $false
}

function Test-PortListening($port) {
    [bool](Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
}

# Stop every JobMatch copy started for this port. Matches by command line,
# because Windows sometimes reports the port's owner as process 0.
# Returns $true when the port ends up free.
function Stop-JobMatchOnPort($port) {
    $copies = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
        Where-Object { $_.CommandLine -match "streamlit run app\.py" -and $_.CommandLine -match "--server\.port\s+$port\b" }
    foreach ($p in $copies) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
    for ($i = 0; $i -lt 10 -and (Test-PortListening $port); $i++) { Start-Sleep -Seconds 1 }
    return -not (Test-PortListening $port)
}

Set-Location $ProjectDir

# 1. Tailscale installed and signed in (after a restart it can take a minute)
if (-not (Test-Path $Tailscale)) {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if ($cmd) { $Tailscale = $cmd.Source } else { Fail "Tailscale is not installed." }
}
Step "Waiting for Tailscale..."
$tsReady = Wait-Until { & $Tailscale status *> $null; $LASTEXITCODE -eq 0 } 120
if (-not $tsReady) { Fail "Tailscale is not signed in. Open Tailscale from the system tray and log in." }

# 2. Password configured (never share the app without one)
$hasPassword = $false
if ($env:JOBMATCH_PASSWORD) { $hasPassword = $true }
elseif ((Test-Path $SecretsFile) -and (Select-String -Path $SecretsFile -Pattern '^\s*app_password\s*=\s*"[^"]+"' -Quiet)) { $hasPassword = $true }
if (-not $hasPassword) {
    Fail "No password set. Create .streamlit\secrets.toml with a line like:  app_password = `"your-password`""
}

# 3. Ollama running (it starts by itself at login; give it time after a restart)
Step "Waiting for Ollama..."
$ollamaReady = Wait-Until { try { Invoke-RestMethod -Uri $OllamaUrl -TimeoutSec 3 | Out-Null; $true } catch { $false } } 120
if (-not $ollamaReady) { Fail "Ollama is not responding on port 12000. Start Ollama first." }

# 4. Clean up leftovers from a previous session that did not stop cleanly
Step "Clearing anything left from a previous session..."
#    An older copy of this script that is still running would take the link
#    down when it eventually stops, so end it first (without its cleanup).
Get-CimInstance Win32_Process -Filter "Name='powershell.exe' OR Name='pwsh.exe'" |
    Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -match "Start-PublicDemo\.ps1" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
#    ...and any "tailscale funnel" it left behind (it blocks a new Funnel with
#    "listener already exists for port 443").
Get-CimInstance Win32_Process -Filter "Name='tailscale.exe'" |
    Where-Object { $_.CommandLine -match "\bfunnel\b" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
if (-not (Stop-JobMatchOnPort $AppPort)) {
    Fail "Port $AppPort is in use by another program (not JobMatch AI)."
}
& $Tailscale funnel reset *> $null

# 5. Start the app, reachable only from this PC (the tunnel forwards to it).
#    Never inherit the local no-password switch.
$env:JOBMATCH_LOCAL_ONLY = $null
Step "Starting JobMatch AI on http://127.0.0.1:$AppPort ..."
$app = Start-Process -FilePath $Python -PassThru -WindowStyle Hidden -ArgumentList @(
    "-m", "streamlit", "run", "app.py",
    "--server.address", "127.0.0.1",
    "--server.port", "$AppPort",
    "--server.headless", "true",
    "--browser.gatherUsageStats", "false"
)

$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Seconds 1
    try { Invoke-WebRequest -Uri "http://127.0.0.1:$AppPort/_stcore/health" -UseBasicParsing -TimeoutSec 2 | Out-Null; $ready = $true; break } catch {}
    if ($app.HasExited) { break }
}
if (-not $ready) {
    if (-not $app.HasExited) { Stop-Process -Id $app.Id -Force }
    Fail "The app did not start. Run it directly to see the error:  .\.venv\Scripts\python.exe -m streamlit run app.py"
}
# Make sure the copy answering is ours: if something else grabbed the port
# first, our copy exits and we would be sharing the wrong program.
Start-Sleep -Seconds 3
if ($app.HasExited) {
    [void](Stop-JobMatchOnPort $AppPort)
    Fail "Another program took port $AppPort while starting. Run this shortcut again."
}

# 6. Share it, and keep sharing until this window closes or Ctrl+C.
$hostName = ((& $Tailscale status --json | ConvertFrom-Json).Self.DNSName).TrimEnd(".")
$publicUrl = "https://$hostName/"
Step "Opening the public link..."
$funnel = $null
try {
    $funnel = Start-Process -FilePath $Tailscale -ArgumentList @("funnel", "$AppPort") -NoNewWindow -PassThru
    Start-Sleep -Seconds 3
    if ($funnel.HasExited) {
        Fail "Tailscale Funnel stopped right away (see the message above)."
    }

    # 7. Check the link from the public internet, the way a phone would reach it:
    #    look the name up in public DNS, then load the page through every
    #    Tailscale relay address it returns (new relays can take ~30s to warm up).
    Write-Host ""
    Step "Checking the link from the internet (up to 90 seconds)..."
    $ips = @()
    foreach ($type in "A", "AAAA") {
        try {
            $answer = (Invoke-RestMethod "https://dns.google/resolve?name=$hostName&type=$type" -TimeoutSec 10).Answer
            $ips += @($answer | Where-Object { $_.type -in 1, 28 } | ForEach-Object { $_.data })
        } catch {}
    }
    $allOk = $false
    if ($ips.Count -eq 0) {
        Write-Host "  Public DNS does not know the link yet." -ForegroundColor Yellow
    } else {
        $pending = [System.Collections.ArrayList]@($ips)
        $deadline = (Get-Date).AddSeconds(90)
        while ($pending.Count -gt 0 -and (Get-Date) -lt $deadline -and -not $funnel.HasExited) {
            foreach ($ip in @($pending)) {
                $target = if ($ip -match ":") { "[$ip]" } else { $ip }
                $code = & $Curl -s -o NUL -w "%{http_code}" --max-time 10 --resolve "${hostName}:443:$target" $publicUrl
                if ($code -eq "200") {
                    Write-Host ("  OK   relay {0}" -f $ip) -ForegroundColor Green
                    [void]$pending.Remove($ip)
                }
            }
            if ($pending.Count -gt 0) { Start-Sleep -Seconds 5 }
        }
        foreach ($ip in $pending) { Write-Host ("  FAIL relay {0}" -f $ip) -ForegroundColor Red }
        $allOk = ($pending.Count -eq 0)
    }

    # Streamlit also needs a live (websocket) connection after the page loads.
    $wsResolve = @()
    $relay4 = $ips | Where-Object { $_ -notmatch ":" } | Select-Object -First 1
    if ($relay4) { $wsResolve = @("--resolve", "${hostName}:443:$relay4") }
    $ws = & $Curl -s -i -N --max-time 5 --http1.1 @wsResolve $("${publicUrl}_stcore/stream") `
        -H "Connection: Upgrade" -H "Upgrade: websocket" -H "Sec-WebSocket-Version: 13" `
        -H "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==" -H "Sec-WebSocket-Protocol: streamlit" 2>$null |
        Select-Object -First 1
    $wsOk = "$ws" -match " 101 "
    if ($wsOk) { Write-Host "  OK   live connection" -ForegroundColor Green }
    else { Write-Host "  FAIL live connection" -ForegroundColor Red; $allOk = $false }

    Write-Host ""
    if ($allOk) {
        Write-Host "  READY - the link works from phones and other networks:" -ForegroundColor Green
    } else {
        Write-Host "  WARNING - some checks failed; the link may not work for everyone yet:" -ForegroundColor Yellow
    }
    Write-Host "  $publicUrl" -ForegroundColor White
    try { Set-Clipboard -Value $publicUrl; Write-Host "  (copied to the clipboard)" -ForegroundColor DarkGray } catch {}
    Write-Host ""
    Write-Host "  Keep this window open. Press Ctrl+C or close it to take the link offline." -ForegroundColor Yellow
    Write-Host ""

    Wait-Process -Id $funnel.Id
}
finally {
    Write-Host ""
    Write-Host "Stopping: taking the link offline and closing the app..." -ForegroundColor Yellow
    if ($funnel -and -not $funnel.HasExited) { Stop-Process -Id $funnel.Id -Force -ErrorAction SilentlyContinue }
    & $Tailscale funnel reset *> $null
    if (-not $app.HasExited) { Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue }
    # Update-JobMatch.ps1 may have restarted the app with a new process;
    # stop whatever JobMatch copy is serving the shared port now.
    [void](Stop-JobMatchOnPort $AppPort)
    Write-Host "Stopped. The link no longer works." -ForegroundColor Yellow
}

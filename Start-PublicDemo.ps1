<#
Start-PublicDemo.ps1
Runs JobMatch AI on this PC and shares it through Tailscale Funnel.
The public link works only while this window stays open.
Press Ctrl+C (or close the window) to take the link offline.

One-time setup: see "Sharing the app" in README_SHARING.md.
#>

$ErrorActionPreference = "Stop"
$ProjectDir = $PSScriptRoot
$AppPort = 8502   # the local-only copy uses 8501; the shared copy always uses 8502
$OllamaUrl = "http://127.0.0.1:12000/api/tags"
$Tailscale = "C:\Program Files\Tailscale\tailscale.exe"
$Python = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$SecretsFile = Join-Path $ProjectDir ".streamlit\secrets.toml"

function Fail($message) {
    Write-Host ""
    Write-Host "NOT STARTED: $message" -ForegroundColor Red
    Write-Host ""
    exit 1
}

Set-Location $ProjectDir

# 1. Tailscale installed and signed in
if (-not (Test-Path $Tailscale)) {
    $cmd = Get-Command tailscale -ErrorAction SilentlyContinue
    if ($cmd) { $Tailscale = $cmd.Source } else { Fail "Tailscale is not installed." }
}
& $Tailscale status *> $null
if ($LASTEXITCODE -ne 0) { Fail "Tailscale is not signed in. Open Tailscale from the system tray and log in." }

# 2. Password configured (never share the app without one)
$hasPassword = $false
if ($env:JOBMATCH_PASSWORD) { $hasPassword = $true }
elseif ((Test-Path $SecretsFile) -and (Select-String -Path $SecretsFile -Pattern '^\s*app_password\s*=\s*"[^"]+"' -Quiet)) { $hasPassword = $true }
if (-not $hasPassword) {
    Fail "No password set. Create .streamlit\secrets.toml with a line like:  app_password = `"your-password`""
}

# 3. Ollama running
try { Invoke-RestMethod -Uri $OllamaUrl -TimeoutSec 5 | Out-Null }
catch { Fail "Ollama is not responding on port 12000. Start Ollama first." }

# 4. Port free
if (Get-NetTCPConnection -LocalPort $AppPort -State Listen -ErrorAction SilentlyContinue) {
    Fail "Port $AppPort is already in use (is the app already running?)."
}

# 5. Start the app, reachable only from this PC (the tunnel forwards to it).
#    Never inherit the local no-password switch.
$env:JOBMATCH_LOCAL_ONLY = $null
Write-Host "Starting JobMatch AI on http://127.0.0.1:$AppPort ..." -ForegroundColor Cyan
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

# 6. Share it. Funnel runs in the foreground, so it stops when this script stops.
Write-Host ""
Write-Host "App is up. Opening the public link (Ctrl+C to stop sharing)..." -ForegroundColor Green
Write-Host ""
try {
    & $Tailscale funnel $AppPort
}
finally {
    Write-Host ""
    Write-Host "Stopping: taking the link offline and closing the app..." -ForegroundColor Yellow
    & $Tailscale funnel reset *> $null
    if (-not $app.HasExited) { Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue }
    # Update-JobMatch.ps1 may have restarted the app with a new process;
    # stop whatever JobMatch copy is serving the shared port now.
    $listener = Get-NetTCPConnection -LocalPort $AppPort -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($listener) {
        $cmdLine = (Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)").CommandLine
        if ($cmdLine -match "streamlit run app\.py") {
            Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "Stopped. The link no longer works." -ForegroundColor Yellow
}

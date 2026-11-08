<#
Update-JobMatch.ps1
One-click update after you (or an AI assistant) changed the code:

  1. shows what changed
  2. runs the regression tests - stops if any fail, so a broken change
     never reaches the online version
  3. commits everything to git (passwords, personal data and backups are
     excluded by .gitignore; the script double-checks)
  4. pushes, if a git remote such as GitHub has been added
  5. restarts the running app copies so they load the new code:
       - the local copy   (127.0.0.1:8501, started by "Start JobMatch AI")
       - the shared copy  (127.0.0.1:8502, behind the public link)
     The public link keeps the same address.

Desktop shortcut: "Update JobMatch AI".
Options: -Message "text"   commit message without asking
         -SkipRestart      do not restart running copies
         -NoPause          do not wait for Enter at the end
#>
param(
    [string]$Message = "",
    [switch]$SkipRestart,
    [switch]$NoPause
)

$ErrorActionPreference = "Stop"
$Project = $PSScriptRoot
$Python = Join-Path $Project ".venv\Scripts\python.exe"
Set-Location $Project

function Write-Step($text) { Write-Host ""; Write-Host "== $text" -ForegroundColor Cyan }

function Finish($code) {
    if (-not $NoPause) { Read-Host "`nPress Enter to close" | Out-Null }
    exit $code
}

function Restart-Copy($port, $localOnly) {
    $listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $listener) {
        Write-Host "  port ${port}: not running (nothing to restart)"
        return
    }

    $process = Get-CimInstance Win32_Process -Filter "ProcessId=$($listener.OwningProcess)"
    if ($process.CommandLine -notmatch "streamlit run app\.py") {
        Write-Host "  port ${port}: used by another program; left alone" -ForegroundColor Yellow
        return
    }

    Stop-Process -Id $listener.OwningProcess -Force
    Start-Sleep -Seconds 2

    $env:JOBMATCH_LOCAL_ONLY = $(if ($localOnly) { "1" } else { $null })
    Start-Process -FilePath $Python -WindowStyle Hidden -ArgumentList @(
        "-m", "streamlit", "run", "app.py",
        "--server.address", "127.0.0.1",
        "--server.port", "$port",
        "--server.headless", "true",
        "--browser.gatherUsageStats", "false"
    ) | Out-Null
    $env:JOBMATCH_LOCAL_ONLY = $null

    for ($i = 0; $i -lt 40; $i++) {
        Start-Sleep -Seconds 1
        try {
            Invoke-WebRequest -Uri "http://127.0.0.1:$port/_stcore/health" -UseBasicParsing -TimeoutSec 2 | Out-Null
            Write-Host "  port ${port}: restarted with the new code" -ForegroundColor Green
            return
        } catch {}
    }
    Write-Host "  port ${port}: did not come back - start it again from the Desktop" -ForegroundColor Red
}

# ---------------------------------------------------------------
# 1. What changed
# ---------------------------------------------------------------
Write-Step "Changes since the last commit"
$changes = @(git status --porcelain)
if ($changes.Count -eq 0) {
    Write-Host "  No code changes to commit."
} else {
    git status --short
}

# ---------------------------------------------------------------
# 2. Tests (only when there is something new)
# ---------------------------------------------------------------
if ($changes.Count -gt 0) {
    Write-Step "Running regression tests"
    $ErrorActionPreference = "Continue"   # warnings on stderr must not abort
    $testOutput = @(& $Python run_regression_tests.py 2>&1 | ForEach-Object { "$_" })
    $testExit = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($testExit -ne 0) {
        $testOutput | Select-Object -Last 25 | ForEach-Object { Write-Host "  $_" }
        Write-Host ""
        Write-Host "TESTS FAILED - nothing was committed and the running app was not restarted." -ForegroundColor Red
        Write-Host "Fix the failure (or ask your AI assistant to), then run this again." -ForegroundColor Red
        Finish 1
    }
    Write-Host "  $($testOutput | Where-Object { $_ -match 'REGRESSION TESTS PASSED' } | Select-Object -Last 1)" -ForegroundColor Green

    # -----------------------------------------------------------
    # 3. Commit
    # -----------------------------------------------------------
    Write-Step "Saving to git"
    git add -A

    $staged = @(git diff --cached --name-only)
    $blocked = $staged | Where-Object {
        $_ -match '(^|/)\.streamlit/secrets\.toml$' -or
        $_ -match '^data/(resumes|feedback|sessions|generated)/' -or
        $_ -match '^data/(resume_profile|updated_resume_profile|requirement_updated_profile)\.json$' -or
        $_ -match '(^|/)\.env' -or
        $_ -match '^backups/'
    }
    if ($blocked) {
        git reset -q
        Write-Host "  STOPPED: these private files would have been committed:" -ForegroundColor Red
        $blocked | ForEach-Object { Write-Host "    $_" -ForegroundColor Red }
        Write-Host "  Add them to .gitignore, then run this again. Nothing was committed." -ForegroundColor Red
        Finish 1
    }

    if (-not $Message) {
        $Message = Read-Host "  Describe the change in a few words (Enter = 'Update JobMatch AI')"
    }
    if (-not $Message.Trim()) {
        $Message = "Update JobMatch AI ($(Get-Date -Format 'yyyy-MM-dd HH:mm'))"
    }

    git commit -q -m $Message
    if ($LASTEXITCODE -ne 0) {
        Write-Host "  git commit failed." -ForegroundColor Red
        Finish 1
    }
    Write-Host "  Committed: $(git log --oneline -1)" -ForegroundColor Green
}

# ---------------------------------------------------------------
# 4. Push, when a remote exists
# ---------------------------------------------------------------
$remotes = @(git remote)
if ($remotes.Count -gt 0) {
    Write-Step "Pushing to $($remotes[0])"
    git push -q $remotes[0] HEAD
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  Pushed." -ForegroundColor Green
    } else {
        Write-Host "  Push failed; the commit is saved locally. Try again later." -ForegroundColor Yellow
    }
}

# ---------------------------------------------------------------
# 5. Restart running copies so they use the new code
# ---------------------------------------------------------------
if (-not $SkipRestart) {
    Write-Step "Restarting the running app copies"
    Restart-Copy 8501 $true    # local copy, no password
    Restart-Copy 8502 $false   # shared copy behind the public link, password
}

Write-Host ""
Write-Host "Done." -ForegroundColor Green
Finish 0

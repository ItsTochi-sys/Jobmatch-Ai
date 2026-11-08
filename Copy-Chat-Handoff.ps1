$ErrorActionPreference = "Stop"

$Project = "C:\Users\jaswa\jobmatch-ai"
$Handoff = Join-Path $Project "CHAT_HANDOFF.md"
$ProgressLog = Join-Path $Project "PROGRESS_LOG.md"
$TestRunner = Join-Path $Project "run_regression_tests.py"
$StateFile = Join-Path $Project ".handoff_file_state.json"

Set-Location $Project

if (-not (Test-Path $Handoff)) {
    throw "CHAT_HANDOFF.md is missing."
}

Write-Host "`nRefreshing JobMatch AI handoff..." -ForegroundColor Cyan

# Build a fresh inventory and fingerprint of project files.
$Excluded = @(
    ".venv", ".git", "__pycache__", ".pytest_cache",
    "node_modules", "dist", "build"
)

$Files = @(Get-ChildItem $Project -File -Recurse -ErrorAction SilentlyContinue |
    Where-Object {
        $Relative = $_.FullName.Substring($Project.Length).TrimStart('\')
        $Parts = $Relative -split '\\'
        ($Parts | Where-Object { $Excluded -contains $_ }).Count -eq 0 -and
        $Relative -notlike "CHAT_HANDOFF.md*" -and
        $Relative -notlike "PROGRESS_LOG.md*" -and
        $Relative -notlike "Copy-Chat-Handoff.ps1*" -and
        $Relative -ne ".handoff_file_state.json"
    })

$CurrentState = @{}
foreach ($File in $Files) {
    $Relative = $File.FullName.Substring($Project.Length).TrimStart('\')
    $CurrentState[$Relative] = "$($File.Length)|$($File.LastWriteTimeUtc.Ticks)"
}

$PreviousState = @{}
if (Test-Path $StateFile) {
    try {
        $Loaded = Get-Content $StateFile -Raw | ConvertFrom-Json
        foreach ($Property in $Loaded.PSObject.Properties) {
            $PreviousState[$Property.Name] = [string]$Property.Value
        }
    }
    catch {
        Write-Warning "Previous change state could not be read; establishing a new baseline."
    }
}

$Changed = @(
    foreach ($Path in $CurrentState.Keys) {
        if (-not $PreviousState.ContainsKey($Path) -or
            $PreviousState[$Path] -ne $CurrentState[$Path]) {
            $Path
        }
    }
)

$Removed = @(
    foreach ($Path in $PreviousState.Keys) {
        if (-not $CurrentState.ContainsKey($Path)) { $Path }
    }
)

# Run regression tests and preserve their real exit status.
$TestStatus = "NOT RUN"
$TestOutput = @("Test runner not found.")

if (Test-Path $TestRunner) {
    $Python = Join-Path $Project ".venv\Scripts\python.exe"

    if (Test-Path $Python) {
        Write-Host "Running regression tests..." -ForegroundColor Cyan
        $TestOutput = @(& $Python $TestRunner 2>&1 | ForEach-Object { "$_" })
        $Code = $LASTEXITCODE

        if ($Code -eq 0) {
            $TestStatus = "PASSED"
            Write-Host "Regression tests passed." -ForegroundColor Green
        }
        else {
            $TestStatus = "FAILED (exit code $Code)"
            Write-Host "Regression tests failed." -ForegroundColor Red
        }
    }
    else {
        $TestStatus = "NOT RUN — project virtual-environment Python missing"
    }
}

# Read Git status when available.
$GitStatus = "No Git repository detected."
if (Test-Path (Join-Path $Project ".git")) {
    $GitLines = @(& git -C $Project status --short --branch 2>&1 |
        ForEach-Object { "$_" })
    if ($LASTEXITCODE -eq 0) {
        $GitStatus = $GitLines -join "`n"
    }
    else {
        $GitStatus = "Git status command failed."
    }
}

# Create generated snapshot.
$Inventory = @(
    "| Path | Last modified | Size |",
    "|---|---|---:|"
)

foreach ($File in ($Files | Sort-Object FullName)) {
    $Relative = $File.FullName.Substring($Project.Length).TrimStart('\')
    $Inventory += "| ``$Relative`` | $($File.LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')) | $($File.Length) bytes |"
}

$ChangedLines = @()
if ($Changed.Count -eq 0 -and $Removed.Count -eq 0) {
    $ChangedLines += "- No project file changes detected since the previous snapshot."
}
else {
    foreach ($Path in $Changed) { $ChangedLines += "- Changed/new: ``$Path``" }
    foreach ($Path in $Removed) { $ChangedLines += "- Removed: ``$Path``" }
}

$Snapshot = @(
    "<!-- AUTO-SNAPSHOT-START -->",
    "# Automatically Refreshed Project Snapshot",
    "",
    "- **Updated:** $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "- **Project:** ``$Project``",
    "- **Regression tests:** $TestStatus",
    "- **Tracked files scanned:** $($Files.Count)",
    "",
    "## Detected changes",
    "",
    ($ChangedLines -join "`r`n"),
    "",
    "## Regression test output",
    "",
    '```text',
    ($TestOutput -join "`r`n"),
    '```',
    "",
    "## Git status",
    "",
    '```text',
    $GitStatus,
    '```',
    "",
    "## Relevant project files",
    "",
    ($Inventory -join "`r`n"),
    "",
    "## Current development objective",
    "",
    "The candidate-response UI and the before-and-after comparison are built and working. Current focus: keep the deterministic matcher conservative, extend regression coverage, and verify soft-skill handling on real postings. See the Session update section for details.",
    "",
    "## Working rules",
    "",
    "- Inspect code before modifying it.",
    "- Back up files before changes.",
    "- Do not inflate scores by relaxing matcher rules.",
    "- Clearly label candidate-provided claims; do not present them as independently verified.",
    "- Run regression tests after relevant code changes and investigate failures.",
    "- Record important ChatGPT decisions and next steps in the milestone log when needed.",
    "",
    "## Next development action",
    "",
    "1) Add the side tests (test_requirement_cleanup, test_organization_anchor, test_time_management) to run_regression_tests.py. 2) Try the time_management candidate branch in the UI. 3) Real-UI check of the semantic rematch path on a job with an eligible soft skill. 4) Fix the stale cosine display. 5) Resume the Kostklip audit and investigate 1.37 vs 2.74 percent.",
    "",
    "<!-- AUTO-SNAPSHOT-END -->"
) -join "`r`n"

$Current = Get-Content $Handoff -Raw -Encoding UTF8
$Start = "<!-- AUTO-SNAPSHOT-START -->"
$End = "<!-- AUTO-SNAPSHOT-END -->"

if ($Current.Contains($Start) -and $Current.Contains($End)) {
    $Pattern = '(?s)<!-- AUTO-SNAPSHOT-START -->.*?<!-- AUTO-SNAPSHOT-END -->'
    $Updated = [regex]::Replace(
        $Current, $Pattern,
        [System.Text.RegularExpressions.MatchEvaluator]{
            param($Match)
            $Snapshot
        },
        1
    )
}
else {
    $Updated = $Current.TrimEnd() + "`r`n`r`n" + $Snapshot + "`r`n"
}

Set-Content -Path $Handoff -Value $Updated -Encoding UTF8

# Record detected file changes automatically, without asking for a note.
if (-not (Test-Path $ProgressLog)) {
    "# JobMatch AI — Progress Log`r`n" |
        Set-Content -Path $ProgressLog -Encoding UTF8
}

$Log = @(
    "",
    "## Automatic update — $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')",
    "- Regression tests: $TestStatus",
    "- Project files scanned: $($Files.Count)",
    ($ChangedLines -join "`r`n")
) -join "`r`n"

Add-Content -Path $ProgressLog -Value $Log -Encoding UTF8

# Save current fingerprint for the next comparison.
$CurrentState | ConvertTo-Json -Depth 5 |
    Set-Content -Path $StateFile -Encoding UTF8

# Copy the complete refreshed handoff.
Get-Content $Handoff -Raw -Encoding UTF8 | Set-Clipboard

Write-Host "`nHANDOFF UPDATED AND COPIED TO CLIPBOARD" -ForegroundColor Green
Write-Host "Handoff: $Handoff"
Write-Host "Progress log: $ProgressLog"
Write-Host "Detected file changes: $($Changed.Count)"
Write-Host "Removed files: $($Removed.Count)"
Write-Host "Regression tests: $TestStatus"
Write-Host "`nPaste into ChatGPT with Ctrl+V."

if ($TestStatus -like "FAILED*") {
    Write-Warning "Do not treat the project as validated until the failed tests are investigated."
}

Read-Host "Press Enter to close"


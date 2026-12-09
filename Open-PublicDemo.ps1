# Lets everyone use the shared copy without the password for a while.
#
#   .\Open-PublicDemo.ps1            open for 24 hours
#   .\Open-PublicDemo.ps1 -Hours 6   open for 6 hours
#   .\Open-PublicDemo.ps1 -Close     ask for the password again now
#   .\Open-PublicDemo.ps1 -Status    show whether it is open
#
# The app reads data\open_access_until.txt on every page load, so this
# takes effect at once, needs no restart, and the password comes back by
# itself when the time is up. Uploaded files are always checked by
# security\upload_guard.py, open or not.

param(
    [ValidateRange(1, 168)]
    [int]$Hours = 24,
    [switch]$Close,
    [switch]$Status
)

$ErrorActionPreference = "Stop"
$File = Join-Path $PSScriptRoot "data\open_access_until.txt"

function Show-Status {
    if (Test-Path $File) {
        $until = [DateTimeOffset]::Parse((Get-Content $File -Raw).Trim())
        if ($until -gt [DateTimeOffset]::UtcNow) {
            $left = $until - [DateTimeOffset]::UtcNow
            Write-Host ("OPEN to everyone until {0:ddd MMM d, h:mm tt} ({1}h {2}m left)." -f `
                $until.ToLocalTime(), [int][math]::Floor($left.TotalHours), $left.Minutes) -ForegroundColor Green
            return
        }
    }
    Write-Host "Password protected (no open window)." -ForegroundColor Yellow
}

if ($Status) { Show-Status; exit 0 }

if ($Close) {
    if (Test-Path $File) { Remove-Item $File -Force }
    Show-Status
    exit 0
}

New-Item -ItemType Directory -Force (Split-Path $File) | Out-Null
$until = [DateTimeOffset]::UtcNow.AddHours($Hours)
Set-Content -Path $File -Value $until.UtcDateTime.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'", [Globalization.CultureInfo]::InvariantCulture) -Encoding ascii
Show-Status
Write-Host "Share https://jobmatch.tail5f2f5b.ts.net/ - it only works while Start-PublicDemo is running."

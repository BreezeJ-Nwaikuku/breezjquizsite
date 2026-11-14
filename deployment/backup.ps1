<#
.SYNOPSIS
    Daily backup of the QuizSite PostgreSQL database.
.NOTES
    Requires: pg_dump at the path below.
    Reads DB name/user/password from Machine-scope env vars:
    DATABASE_NAME, DATABASE_USER, DATABASE_PASSWORD, DATABASE_HOST, DATABASE_PORT.
#>

[CmdletBinding()]
param(
    [string]$Root = "C:\QuizSite\backups",
    [int]$KeepDaily = 7,
    [int]$KeepWeekly = 4
)

$ErrorActionPreference = "Stop"

# ---- Config ----
$DbName     = $env:DATABASE_NAME
$DbUser     = $env:DATABASE_USER
$DbHost     = if ($env:DATABASE_HOST) { $env:DATABASE_HOST } else { "127.0.0.1" }
$DbPort     = if ($env:DATABASE_PORT) { $env:DATABASE_PORT } else { "5432" }
$DbPassword = $env:DATABASE_PASSWORD

# ---- Paths ----
$DailyDir  = Join-Path $Root "daily"
$WeeklyDir = Join-Path $Root "weekly"
$LogDir    = Join-Path $Root "logs"
$LogFile   = Join-Path $LogDir "backup.log"
$PgDumpPath = "C:\Program Files\PostgreSQL\18\bin\pg_dump.exe"

foreach ($d in @($DailyDir, $WeeklyDir, $LogDir)) {
    if (-not (Test-Path $d)) { New-Item -ItemType Directory -Path $d -Force | Out-Null }
}

function Write-Log {
    param([string]$Message, [string]$Level = "INFO")
    $line = "{0} [{1}] {2}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $Level, $Message
    Add-Content -Path $LogFile -Value $line
    Write-Host $line
}

# ---- Preconditions (checked AFTER Write-Log exists) ----
if (-not $DbName)     { throw "DATABASE_NAME is not set." }
if (-not $DbUser)     { throw "DATABASE_USER is not set." }
if (-not $DbPassword) { throw "DATABASE_PASSWORD is not set." }
if (-not (Test-Path $PgDumpPath)) {
    throw "pg_dump not found at $PgDumpPath"
}
Write-Log "Using pg_dump: $PgDumpPath"

# ---- Filename ----
$today = Get-Date
$dateTag = $today.ToString("yyyy-MM-dd")
$dailyFile = Join-Path $DailyDir ("quiz_{0}.dump" -f $dateTag)

Write-Log "Backup started -> $dailyFile"

# ---- Run pg_dump ----
$env:PGPASSWORD = $DbPassword
try {
    & $PgDumpPath `
        --host=$DbHost `
        --port=$DbPort `
        --username=$DbUser `
        --format=custom `
        --compress=9 `
        --file="$dailyFile" `
        $DbName 2>&1 | ForEach-Object { Write-Log $_ "DUMP" }

    if ($LASTEXITCODE -ne 0) { throw "pg_dump exited with code $LASTEXITCODE" }
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

if (-not (Test-Path $dailyFile)) { throw "pg_dump did not produce $dailyFile" }
$sizeMB = [math]::Round((Get-Item $dailyFile).Length / 1MB, 2)
Write-Log "Backup written ($sizeMB MB)"

# ---- Weekly rollover: on Monday, copy today's dump to weekly ----
if ($today.DayOfWeek -eq [System.DayOfWeek]::Monday) {
    $isoWeek = [System.Globalization.ISOWeek]::GetWeekOfYear($today)
    $isoYear = [System.Globalization.ISOWeek]::GetYear($today)
    $weeklyFile = Join-Path $WeeklyDir ("quiz_{0}-W{1:D2}.dump" -f $isoYear, $isoWeek)
    Copy-Item -Path $dailyFile -Destination $weeklyFile -Force
    Write-Log "Weekly rollover -> $weeklyFile"
}

# ---- Retention: keep last N daily ----
$dailyFiles = Get-ChildItem -Path $DailyDir -Filter "quiz_*.dump" |
    Sort-Object LastWriteTime -Descending
if ($dailyFiles.Count -gt $KeepDaily) {
    $toDelete = $dailyFiles | Select-Object -Skip $KeepDaily
    foreach ($f in $toDelete) {
        Remove-Item $f.FullName -Force
        Write-Log "Pruned daily: $($f.Name)"
    }
}

# ---- Retention: keep last N weekly ----
$weeklyFiles = Get-ChildItem -Path $WeeklyDir -Filter "quiz_*.dump" |
    Sort-Object LastWriteTime -Descending
if ($weeklyFiles.Count -gt $KeepWeekly) {
    $toDelete = $weeklyFiles | Select-Object -Skip $KeepWeekly
    foreach ($f in $toDelete) {
        Remove-Item $f.FullName -Force
        Write-Log "Pruned weekly: $($f.Name)"
    }
}

Write-Log "Backup completed successfully"
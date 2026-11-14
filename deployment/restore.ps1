<#
.SYNOPSIS
    Restore a PostgreSQL dump into the QuizSite database.
    DESTRUCTIVE — will drop and recreate all tables.
#>

[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [string]$DumpFile,
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$DbName     = $env:DATABASE_NAME
$DbUser     = $env:DATABASE_USER
$DbHost     = if ($env:DATABASE_HOST) { $env:DATABASE_HOST } else { "127.0.0.1" }
$DbPort     = if ($env:DATABASE_PORT) { $env:DATABASE_PORT } else { "5432" }
$DbPassword = $env:DATABASE_PASSWORD

if (-not (Test-Path $DumpFile)) { throw "Dump file not found: $DumpFile" }
if (-not $Force) {
    $confirm = Read-Host "This will DROP and RECREATE all tables in '$DbName'. Type RESTORE to proceed"
    if ($confirm -ne "RESTORE") { throw "Aborted by user." }
}

Write-Host "Restoring $DumpFile -> $DbName @ ${DbHost}:$DbPort"
$env:PGPASSWORD = $DbPassword
try {
    & pg_restore `
        --host=$DbHost `
        --port=$DbPort `
        --username=$DbUser `
        --dbname=$DbName `
        --clean `
        --if-exists `
        --no-owner `
        --no-privileges `
        --verbose `
        $DumpFile 2>&1 | ForEach-Object { Write-Host $_ }

    if ($LASTEXITCODE -ne 0) { throw "pg_restore exited with code $LASTEXITCODE" }
} finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

Write-Host "Restore complete."
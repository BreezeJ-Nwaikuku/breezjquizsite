# scan.ps1 — full-project diagnostic for QuizSite
# Run from C:\Users\USER\OneDrive\Desktop\QuizSite with venv active:
#   .\scan.ps1

$ErrorActionPreference = "Continue"
$script:fails = 0
$script:warns = 0

function Test-OK($msg)   { Write-Host "  [PASS] $msg" -ForegroundColor Green }
function Test-Fail($msg) { Write-Host "  [FAIL] $msg" -ForegroundColor Red; $script:fails++ }
function Test-Warn($msg) { Write-Host "  [WARN] $msg" -ForegroundColor Yellow; $script:warns++ }

Write-Host ""
Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host " QuizSite diagnostic scan" -ForegroundColor Cyan
Write-Host "================================================================================" -ForegroundColor Cyan

# ============================================================================
# 1. Django system check
# ============================================================================
Write-Host ""
Write-Host "1. Django system check" -ForegroundColor Cyan
$check = python manage.py check 2>&1 | Out-String
if ($check -match "System check identified no issues") {
    Test-OK "System check passed"
} else {
    Test-Fail "System check failed:"
    Write-Host $check
}

# ============================================================================
# 2. Migrations pending
# ============================================================================
Write-Host ""
Write-Host "2. Pending migrations" -ForegroundColor Cyan
$mm = python manage.py makemigrations --check --dry-run 2>&1 | Out-String
if ($mm -match "No changes detected") {
    Test-OK "No pending migrations"
} else {
    Test-Warn "There are pending model changes:"
    Write-Host $mm
}

# ============================================================================
# 3. Un-namespaced template URLs ({% url 'name' %} missing the app prefix)
# ============================================================================
Write-Host ""
Write-Host "3. Template URL namespacing" -ForegroundColor Cyan
$badUrls = Get-ChildItem -Recurse -Include *.html templates |
    Select-String -Pattern "\{%\s*url\s+['`"]([^'`":]+)['`"]" |
    Where-Object {
        # Skip any {% url 'name:view' %} — those are fine.
        # A raw name with no colon is the bug.
        $_.Matches[0].Groups[1].Value -notmatch ':'
    }
if (-not $badUrls) {
    Test-OK "All {% url %} tags are namespaced"
} else {
    Test-Fail "Un-namespaced template URLs found:"
    $badUrls | ForEach-Object { Write-Host "    $($_.Path):$($_.LineNumber): $($_.Line.Trim())" }
}

# ============================================================================
# 4. Stale model attribute references in .py and .html
# ============================================================================
Write-Host ""
Write-Host "4. Stale field/attribute references" -ForegroundColor Cyan
$stalePatterns = @(
    'full_display_name',
    'display_name',
    '\.is_administrator\b',
    '\.deactivated_at\b',
    '\.is_deactivated\b',
    '\.last_login_ip\b',
    '\.completed_at\b',
    '\.score_points\b',
    '\.score_possible\b',
    '\.reveal_answers_after_snapshot\b',
    '\.current_question_started_at\b'
)
$staleHits = Get-ChildItem -Recurse -Include *.py,*.html |
    Where-Object { $_.FullName -notmatch '\\venv\\|\\_backup|\\migrations\\|\\__pycache__\\' } |
    Select-String -Pattern $stalePatterns
if (-not $staleHits) {
    Test-OK "No stale attribute references"
} else {
    Test-Fail "Stale attribute references found (these will crash at runtime):"
    $staleHits | ForEach-Object { Write-Host "    $($_.Path):$($_.LineNumber): $($_.Line.Trim())" }
}

# ============================================================================
# 5. Relative imports across top-level apps (from ..foo)
# ============================================================================
Write-Host ""
Write-Host "5. Cross-app import style" -ForegroundColor Cyan
$badImports = Get-ChildItem -Recurse -Include *.py |
    Where-Object { $_.FullName -notmatch '\\venv\\|\\_backup|\\migrations\\|\\__pycache__\\' } |
    Select-String -Pattern '^\s*from\s+(\.\.|apps\.)'
if (-not $badImports) {
    Test-OK "All cross-app imports use absolute paths"
} else {
    Test-Fail "Relative (from ..) or apps.* imports found (will break at import time):"
    $badImports | ForEach-Object { Write-Host "    $($_.Path):$($_.LineNumber): $($_.Line.Trim())" }
}

# ============================================================================
# 6. Non-ASCII corruption in JS/HTML (mojibake from PowerShell encoding)
# ============================================================================
Write-Host ""
Write-Host "6. Encoding corruption in JS/HTML" -ForegroundColor Cyan
$mojibake = Get-ChildItem -Recurse -Include *.js,*.html,*.css |
    Where-Object { $_.FullName -notmatch '\\venv\\|\\_backup|\\__pycache__\\' } |
    Select-String -Pattern 'â€|â€¦|Â·|Ã©|Ã¨|Ãª'
if (-not $mojibake) {
    Test-OK "No mojibake/encoding corruption"
} else {
    Test-Warn "Encoding corruption found (may break JS parsing):"
    $mojibake | ForEach-Object { Write-Host "    $($_.Path):$($_.LineNumber): $($_.Line.Trim())" }
}

# ============================================================================
# 7. Orphan templates that reference stale namespaces
# ============================================================================
Write-Host ""
Write-Host "7. Stale namespaces in templates" -ForegroundColor Cyan
$staleNs = Get-ChildItem -Recurse -Include *.html templates |
    Select-String -Pattern "\{%\s*url\s+['`"](?:teacher|student):" 
if (-not $staleNs) {
    Test-OK "No references to nonexistent namespaces (teacher:/student:)"
} else {
    Test-Warn "Templates use old namespaces (teacher:/student:) which don't exist anymore:"
    $staleNs | ForEach-Object { Write-Host "    $($_.Path):$($_.LineNumber): $($_.Line.Trim())" }
    Write-Host "    (These files are likely orphans from an old codebase — consider deleting them.)"
}

# ============================================================================
# 8. Python test suite (skip with -SkipTests if you want a fast scan)
# ============================================================================
Write-Host ""
Write-Host "8. Automated test suite" -ForegroundColor Cyan
if ($args -contains "-SkipTests") {
    Test-Warn "Skipped (run without -SkipTests to include)"
} else {
    $testOut = python manage.py test 2>&1 | Out-String
    if ($testOut -match "OK$" -or $testOut -match "OK \(.*\)") {
        Test-OK "All tests pass"
    } elseif ($testOut -match "FAILED") {
        Test-Fail "Test failures:"
        Write-Host $testOut
    } else {
        Test-Warn "Test output unclear, inspect manually:"
        Write-Host $testOut.Substring(0, [Math]::Min(2000, $testOut.Length))
    }
}

# ============================================================================
# Summary
# ============================================================================
Write-Host ""
Write-Host "================================================================================" -ForegroundColor Cyan
if ($script:fails -eq 0) {
    Write-Host " RESULT: $($script:fails) failures, $($script:warns) warnings" -ForegroundColor Green
    Write-Host " The codebase looks structurally clean." -ForegroundColor Green
} else {
    Write-Host " RESULT: $($script:fails) failures, $($script:warns) warnings" -ForegroundColor Red
    Write-Host " Fix the [FAIL] lines above before deploying." -ForegroundColor Red
}
Write-Host "================================================================================" -ForegroundColor Cyan
Write-Host ""
# kill-port.ps1 — kill all runserver processes on a given port
# Usage: .\kill-port.ps1 8000

param(
    [int]$Port = 8000
)

Write-Host "Attempting to kill processes on port $Port..."
$killed = 0

1..5 | ForEach-Object {
    $conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    if ($conn) {
        $pid_target = $conn.OwningProcess
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId = $pid_target" -ErrorAction SilentlyContinue
        if ($proc -and $proc.ParentProcessId -and $proc.ParentProcessId -ne 0) {
            Write-Host "  Killing parent $($proc.ParentProcessId) and child $pid_target"
            Stop-Process -Id $proc.ParentProcessId -Force -ErrorAction SilentlyContinue
            $killed++
        }
        Stop-Process -Id $pid_target -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
}

$conn = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($conn) {
    Write-Host "FAILED: Port $Port still in use by PID $($conn.OwningProcess)" -ForegroundColor Red
    exit 1
} else {
    Write-Host "SUCCESS: Port $Port is now free. Killed $killed pair(s)." -ForegroundColor Green
    exit 0
}
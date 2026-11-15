@echo off
REM Start Caddy with the QuizSite config
REM Run from the project root: deployment\START-CADDY.bat

cd /d "%~dp0.."

if not exist "logs" mkdir logs

echo Starting Caddy...
echo Config: deployment\Caddyfile
echo HTTPS URL: https://quiz.school.local/
echo.
echo Press Ctrl+C to stop.
echo.

caddy run --config deployment\Caddyfile --adapter caddyfile

pause
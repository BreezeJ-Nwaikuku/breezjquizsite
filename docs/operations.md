## Backup and restore

See `deployment/README.md` for the full procedure.

### Daily operation (automatic)

Task Scheduler runs `deployment\backup.ps1` at 02:00 daily.
Files land in `C:\QuizSite\backups\daily\quiz_YYYY-MM-DD.dump`.
Retention: 7 daily + 4 weekly.

### Verifying backups run

    Get-Content C:\QuizSite\backups\logs\backup.log -Tail 20

Should show "Backup completed successfully" from the last run.

### Restoring from backup

    powershell -ExecutionPolicy Bypass -File deployment\restore.ps1 -DumpFile "C:\QuizSite\backups\daily\quiz_YYYY-MM-DD.dump"

### Testing the restore (quarterly)

Restore into a throwaway database (see README) — never overwrite production to test.

### Retention and offsite copies

Local backups only protect against accidental deletion, not disk failure.
Copy the daily folder to an external drive every Friday.
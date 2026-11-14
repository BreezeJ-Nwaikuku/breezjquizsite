# QuizSite deployment scripts

## First-time setup

Run these once, in an **elevated PowerShell** (Run as Administrator):

    [Environment]::SetEnvironmentVariable("DATABASE_NAME", "quiz_site_db", "Machine")
    [Environment]::SetEnvironmentVariable("DATABASE_USER", "quiz_user", "Machine")
    [Environment]::SetEnvironmentVariable("DATABASE_PASSWORD", "<your real password>", "Machine")
    [Environment]::SetEnvironmentVariable("DATABASE_HOST", "127.0.0.1", "Machine")
    [Environment]::SetEnvironmentVariable("DATABASE_PORT", "5432", "Machine")

Then import the scheduled task:

    Task Scheduler -> Action -> Import Task -> pick backup_task.xml

The backup will run nightly at 02:00.

## Run a backup manually

    powershell -ExecutionPolicy Bypass -File deployment\backup.ps1

Success: last line of `backups\logs\backup.log` says "Backup completed successfully".
Failure: log shows the pg_dump error, Task Scheduler shows the run as failed.

## Restore from a specific dump

    powershell -ExecutionPolicy Bypass -File deployment\restore.ps1 -DumpFile "C:\QuizSite\backups\daily\quiz_2026-11-14.dump"

Type `RESTORE` at the prompt to confirm. This is destructive — it drops all tables.

## Verify the restore worked (do this quarterly)

    # 1. Restore to a throwaway database, not production
    psql -U quiz_user -h 127.0.0.1 -c "CREATE DATABASE quiz_restore_test;"
    $env:PGPASSWORD="<pw>"; pg_restore -U quiz_user -h 127.0.0.1 -d quiz_restore_test --no-owner --no-privileges "backups\daily\latest.dump"
    psql -U quiz_user -h 127.0.0.1 -d quiz_restore_test -c "SELECT COUNT(*) FROM attempts_attempt;"
    # Compare to production count. If close, restore works.
    psql -U quiz_user -h 127.0.0.1 -c "DROP DATABASE quiz_restore_test;"

## IMPORTANT: local backups are not 3-2-1

By default, backups live on `C:\QuizSite\backups\` — **the same disk as the database**.
If that disk fails, both are gone.

You MUST periodically copy `backups\daily\` to an external USB drive or another computer.
Do this weekly. Set a recurring reminder.

For a school, minimum acceptable policy:
- Copy the latest `backups\daily\quiz_*.dump` to a USB drive every Friday
- Keep the USB drive in a locked drawer separate from the server

### Question bank

Each teacher has a private question bank. Save a quiz question with one click
("Save to bank" on any quiz edit page), then reuse it in any future quiz
("From bank" on quiz edit). Bank questions are per-teacher — no sharing in v1.

**Design note:** adding a bank question to a quiz makes a **snapshot copy**.
Deleting a bank question does not affect quizzes that already copied it. This
protects historical student attempts and scores.

See `docs/architecture.md` (Question bank) for the model design and
`docs/operations.md` (Question bank — operations) for admin tasks.
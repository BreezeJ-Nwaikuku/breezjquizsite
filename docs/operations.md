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


## Health endpoint

`GET /health/` returns JSON describing the current state of the application.

### Response format

Healthy — HTTP 200:
```json
{
  "status": "ok",
  "db": "ok",
  "db_response_ms": 3,
  "version": "1.0.0",
  "uptime_seconds": 86400,
  "server_time": "2026-11-14T11:50:00+0100"
}

## Question bank — operations

### Day-to-day use

Nothing to do — teachers manage their own bank through the UI.

### Admin tasks

**View a teacher's bank:** `/admin/quizzes/bankquestion/?owner__username=<teacher>`

**Bulk-deactivate obsolete questions:** select rows in admin → Actions →
"Deactivate selected bank questions". Deactivated questions disappear from
teachers' pickers immediately, but are preserved in the DB.

**Bulk-delete questions** (rare, irreversible): select rows → Actions → "Delete
selected bank questions". This deletes the bank question + its choices. Quizzes
that already copied the question are **not affected** — the copy is independent.

### When a teacher leaves the school

Bank questions are owned by the teacher via `PROTECT` on the FK. **You cannot
delete a teacher account while they have bank questions.** Two options:

**Option 1 — preserve (recommended):** leave the account deactivated
(`is_active=False`) but do not delete it. Bank questions and audit entries
remain intact. This is the default — it's what `deactivate_users` admin action
does.

**Option 2 — transfer:** reassign their bank questions to another teacher via
a management command (not built yet — see "future work" below), then delete.

**Option 3 — purge (destructive):** delete their bank questions manually in
admin, then delete the user. **Historical quiz attempts are not affected** (as
long as the quizzes themselves are owned by someone else or archived).

### Storage growth

Each bank question is ~1KB. A teacher with 1,000 bank questions uses ~1MB.
The full bank table across 50 teachers at 1,000 questions each is ~50MB — well
within a school's PostgreSQL budget.

### Backup

The bank is part of the standard `pg_dump` daily backup. **No special handling
needed.** The `audit_purge` command doesn't touch bank questions — they have
no retention limit.

### Future work (not in v1)

- **Transfer bank questions between teachers** — a management command that
  reassigns `BankQuestion.owner`. Needed when a teacher leaves.
- **Shared school-wide bank** — add `visibility = CharField(choices=[private, shared])`
  to `BankQuestion`, plus a second picker filter. 10-minute migration +
  15-minute view change.
- **Import/export** — CSV export of a teacher's bank for portability. Rides on
  the same `audit_export` pattern.


## Data retention

### Anonymize a student

When a student leaves the school and requests deletion of their personal data,
anonymize them (keeps aggregate data, removes PII):

```powershell
# Preview
python manage.py anonymize_student --reg-number REG_001

# Actually do it
python manage.py anonymize_student --reg-number REG_001 --force
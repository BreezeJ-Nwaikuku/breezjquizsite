## Logging

Application logs are written to `logs/quiz.log` (rotated daily, 14 days retained).
Errors also go to `logs/error.log` (rotated daily, 30 days retained).

### What's logged

- Application INFO/WARNING/ERROR messages from `apps.*` loggers
- `django.request` ERROR — request failures with tracebacks
- `django.security` WARNING — CSRF failures, suspicious requests
- `axes` WARNING — login lockouts and failed authentication

### What's NOT logged

- Passwords (Django's auth system redacts these)
- Session tokens
- Database passwords
- Request bodies on login attempts

### Viewing recent errors

    Get-Content logs\error.log -Tail 50

### Viewing recent activity

    Get-Content logs\quiz.log -Tail 100

### Retention and rotation

`quiz.log` rotates at midnight. After 14 days, the oldest file is deleted.
`error.log` rotates at midnight. After 30 days, the oldest is deleted.

Filenames look like:
    quiz.log                 (today)
    quiz.log.2026-11-13      (yesterday)
    quiz.log.2026-11-12
    ...
    quiz.log.2026-10-31      (oldest, deleted soon)


## Audit log

### What is logged

Every action that changes state or touches a record of consequence:

- **Auth**: login success, login failure (username only, never the password), logout
- **Users**: created, updated, deactivated, reactivated
- **Quizzes**: created, published, unpublished, archived, deleted
- **Questions**: created, updated, deleted
- **Assignments**: created, deleted
- **Classrooms**: created, updated, deleted, member added/removed
- **Attempts**: started, completed (with score), deleted

### What is NOT logged

- **Passwords** — never, under any circumstances
- **Session tokens** — never
- **Read-only page views** — a visit to the dashboard isn't audited; only actions
- **Full record dumps** — the `metadata` field contains context (e.g., `{"from_status": "draft", "to_status": "published"}`), not full copies of records

### Retention

- **Default retention: 2 years** (730 days)
- Entries are append-only — no code path can update or delete them except `audit_purge`
- Purge requires explicit `--older-than` >= 30 days and `--force`
- The most recent 100 entries are always preserved regardless of purge settings

### Access

- **Admins** see all entries via `/admin/audit/auditlog/` and `/audit/`
- **Teachers** see their own actions and actions affecting their quizzes via `/audit/`
- **Students** cannot access the audit log at all (403)

### Reporting

To export a period to CSV:

    python manage.py audit_export --from 2026-01-01 --to 2026-06-30 --output reports/term1.csv

To see recent activity at a glance:

    python manage.py audit_stats --days 7

To inspect the log via SQL:

    python manage.py shell -c "
    from audit.models import AuditLog
    for e in AuditLog.objects.order_by('-created_at')[:20]:
        print(e.created_at, e.action, e.actor, e.target_repr)
    "

### When to review

- **Weekly** — check `audit_stats` for unusual patterns (many failed logins, many deletions)
- **After any incident** — search for the specific target, actor, or timeframe
- **Before purge** — export a full archive to CSV for the school's records
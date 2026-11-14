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
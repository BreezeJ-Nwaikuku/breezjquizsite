# Waiting room — behavior contract

## Student flow
1. Admin registers the student with a reg number (Django admin → Users → Add).
2. Admin generates an access link (admin action "Generate a fresh login link").
   Link format: `/accounts/join/<uuid>/`. This is reusable until revoked.
3. Student clicks the link → signed in automatically → dashboard.
4. On the dashboard, every published quiz inside its availability window shows
   "Enter waiting room" (if not started) or "Take quiz" (if started).
5. Waiting room page shows:
   - "You are signed in as <reg_number>."
   - Live list of every reg number currently in that quiz's waiting room.
   - Polls `status.json` every 2.5 s.
6. When the teacher presses Start:
   - `Quiz.quiz_started_at = now()`.
   - Every waiting student's next poll sees `started: true`, and their browser
     navigates to `take/<quiz_id>/`.
7. On the take page, the first question's timer starts the moment the browser
   loads it (B2). Subsequent questions' timers start on their own first load.

## Admin/teacher flow
1. Teacher publishes the quiz (draft → published).
2. Teacher/owner opens "Waiting room" from the quiz edit page.
3. Sees the live list of waiting reg numbers.
4. Presses START QUIZ. Idempotent — pressing again does not restart the clock.

## Guarantees
- A student cannot take a quiz that hasn't been started: `build_attempt()` raises
  `PermissionError` if `quiz.quiz_started_at is None`.
- The waiting room list is visible only to logged-in users who are themselves
  assigned to the quiz. Anonymous users are redirected to login.
- The list shows reg numbers only. No names. No email. No IP.
- Once started, waiting entries are closed (`left_at = now()`), so the list
  becomes empty for late joiners.

## Known limitations
- No WebSockets; the room uses polling. With 100 students polling every 2.5 s,
  that's ~40 requests/second on the LAN — trivially handled by gunicorn on any
  modern PC.
- "Un-starting" a quiz is not supported in v1. To reset, archive and clone the
  quiz.
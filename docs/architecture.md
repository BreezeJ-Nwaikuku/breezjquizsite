## Question bank (item 13)

### Purpose

Teachers can save quiz questions to a **personal question bank** and reuse them
across future quizzes without retyping. The bank is the answer to "I made 40
great questions last term, why do I have to build them all again?"

### Data model

- **`BankQuestion`** — owned by one teacher. Fields: `text`, `explanation`,
  `points`, `tags` (comma-separated), `is_active`.
- **`BankChoice`** — one row per choice. ForeignKey to `BankQuestion` with
  `on_delete=CASCADE`.

**Why a separate model, not a flag on `Question`:** `Question` is scoped to a
specific quiz with a specific order and cannot exist outside one.
`BankQuestion` is a template with no quiz. They are different concepts; they
deserve different tables.

### The snapshot rule — the most important design decision

**Adding a bank question to a quiz copies its content** into a new `Question`
and new `Choice` rows. The quiz question is a snapshot, not a live reference.

**Consequence:** deleting or editing a bank question does **not** affect
quizzes that already added it.

**Why:** a quiz question that was answered by students is now part of
historical records. If it were a live reference, editing a bank question after
students had taken the quiz would silently change their historical attempts
and scores. Snapshots protect the audit trail.

This rule is enforced by `test_deleting_bank_does_not_affect_quiz` in
`tests/test_question_bank.py`. **If that test ever fails, do not "fix the
test" — the test is right, the code broke.**

### Scoping

- **Owner-scoped:** each teacher's bank is invisible to other teachers. Enforced
  in every view and service function via `owner=request.user`.
- **Admin override:** admins can view/edit any teacher's bank via Django admin
  (`/admin/quizzes/bankquestion/`).
- **No sharing in v1.** A shared school-wide bank is a future feature; the
  current model supports it cleanly (add a `visibility` field to `BankQuestion`
  — it's a 10-minute migration).

### Service layer

`quizzes/services.py` has 6 functions the bank depends on. Never call the
models directly from views — use these:

| Function | What it does |
|---|---|
| `save_question_to_bank(question, owner)` | Copy a quiz `Question` + its `Choice`s into the owner's bank |
| `copy_bank_to_question(bank_question, quiz, owner)` | Copy a bank question into a quiz as a new `Question` |
| `bulk_copy_bank_to_quiz(bank_questions, quiz, owner)` | Same, for a list — preserves order |
| `deactivate_bank_question(bq, owner)` | Hide from pickers (soft-hide, not delete) |
| `reactivate_bank_question(bq, owner)` | Restore visibility |
| `search_bank_questions(owner, query, active_only)` | Query helper with text/tag/explanation search |

All raise `PermissionDenied` if the owner doesn't match. This is the last line
of defense — even if a view forgets a permission check, the service refuses.

### UI flow

1. **Save:** from any quiz edit page, each question has a "Save to bank" button
   (`POST /quizzes/<quiz_pk>/questions/<q_pk>/save-to-bank/`).
2. **View bank:** `/quizzes/bank/` — searchable, tag-filterable, sortable,
   paginated 25 at a time.
3. **Create directly:** `/quizzes/bank/new/` — for questions the teacher wants
   to write fresh, not copy from a quiz.
4. **Edit:** `/quizzes/bank/<pk>/edit/` — form + choice formset.
5. **Delete:** `/quizzes/bank/<pk>/delete/` — POST only, confirmation modal.
6. **Add to quiz:** `/quizzes/<uuid>/bulk-add-from-bank/` — checkbox picker,
   search/filter, "Select all", "Add N selected".

### Audit

Every save, add-to-quiz, deactivate, and reactivate is written to the audit
log with `AuditAction.BANK_*`. Full audit history is visible to teachers at
`/audit/` (their own) and to admins at `/admin/audit/auditlog/`.
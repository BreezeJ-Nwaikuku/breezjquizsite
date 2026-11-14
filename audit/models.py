"""
Audit log model — append-only, immutable record of who did what and when.

Design notes:
  - Rows are never updated or deleted by app code. Only `audit_purge`
    (a management command) can delete old rows, and only by explicit admin run.
  - `target_id` is a CharField, not an FK, so log entries survive the target
    being deleted (deleting a quiz leaves the "admin X deleted quiz Y" entry).
  - `metadata` is JSON — stores context like {"from_status": "draft", "to_status": "published"}.
    Never stores passwords, session tokens, or full record dumps.
"""

from django.conf import settings
from django.db import models




class AuditAction(models.TextChoices):
    # Auth
    LOGIN_SUCCESS = "auth.login.success", "Login success"
    LOGIN_FAILED = "auth.login.failed", "Login failed"
    LOGOUT = "auth.logout", "Logout"
    PASSWORD_CHANGED = "auth.password_changed", "Password changed"

    # Users
    USER_CREATED = "user.created", "User created"
    USER_UPDATED = "user.updated", "User updated"
    USER_DEACTIVATED = "user.deactivated", "User deactivated"
    USER_REACTIVATED = "user.reactivated", "User reactivated"
    USER_DELETED = "user.deleted", "User deleted"

    # Quizzes
    QUIZ_CREATED = "quiz.created", "Quiz created"
    QUIZ_UPDATED = "quiz.updated", "Quiz updated"
    QUIZ_PUBLISHED = "quiz.published", "Quiz published"
    QUIZ_UNPUBLISHED = "quiz.unpublished", "Quiz unpublished"
    QUIZ_ARCHIVED = "quiz.archived", "Quiz archived"
    QUIZ_DELETED = "quiz.deleted", "Quiz deleted"
    QUIZ_STARTED = "quiz.started", "Quiz started (waiting room released)"

    # Questions
    QUESTION_CREATED = "question.created", "Question created"
    QUESTION_UPDATED = "question.updated", "Question updated"
    QUESTION_DELETED = "question.deleted", "Question deleted"

    # Question bank
    BANK_QUESTION_SAVED = "bank.question_saved", "Question saved to bank"
    BANK_QUESTION_ADDED_TO_QUIZ = "bank.question_added_to_quiz", "Bank question added to quiz"
    BANK_QUESTION_DEACTIVATED = "bank.question_deactivated", "Bank question deactivated"
    BANK_QUESTION_REACTIVATED = "bank.question_reactivated", "Bank question reactivated"

    # Assignments
    ASSIGNMENT_CREATED = "assignment.created", "Assignment created"
    ASSIGNMENT_DELETED = "assignment.deleted", "Assignment deleted"

    # Classrooms
    CLASSROOM_CREATED = "classroom.created", "Classroom created"
    CLASSROOM_UPDATED = "classroom.updated", "Classroom updated"
    CLASSROOM_DELETED = "classroom.deleted", "Classroom deleted"
    CLASSROOM_MEMBER_ADDED = "classroom.member_added", "Classroom member added"
    CLASSROOM_MEMBER_REMOVED = "classroom.member_removed", "Classroom member removed"

    # Attempts
    ATTEMPT_STARTED = "attempt.started", "Attempt started"
    ATTEMPT_COMPLETED = "attempt.completed", "Attempt completed"
    ATTEMPT_DELETED = "attempt.deleted", "Attempt deleted (manual)"
    ATTEMPT_RECOVERED = "attempt.recovered", "Attempt recovered after disconnect"


class AuditLog(models.Model):
    """
    One row per auditable event. Append-only.
    """

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    # Who. Null when the action is system-initiated (e.g., a cron purge).
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name="audit_entries",
        help_text="The user who took the action. Null for system actions.",
    )

    action = models.CharField(
        max_length=64,
        choices=AuditAction.choices,
        db_index=True,
    )

    # What. `target_type` mirrors the Django app_label.model_name convention.
    target_type = models.CharField(max_length=64, db_index=True)
    target_id = models.CharField(max_length=64, db_index=True)
    target_repr = models.CharField(max_length=255, blank=True)

    # Context. Never contains passwords, session tokens, or full record dumps.
    metadata = models.JSONField(default=dict, blank=True)

    # Request context (best-effort — may be empty for system actions).
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at"]),
            models.Index(fields=["actor", "-created_at"]),
            models.Index(fields=["action", "-created_at"]),
            models.Index(fields=["target_type", "target_id"]),
        ]
        verbose_name = "audit entry"
        verbose_name_plural = "audit log"

    def __str__(self):
        return f"[{self.created_at:%Y-%m-%d %H:%M}] {self.action} {self.target_repr}"
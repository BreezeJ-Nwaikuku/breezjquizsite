import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class Attempt(models.Model):
    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In progress"
        COMPLETED = "completed", "Completed"
        EXPIRED = "expired", "Expired"
        ABANDONED = "abandoned", "Abandoned"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quiz = models.ForeignKey("quizzes.Quiz", on_delete=models.PROTECT, related_name="attempts")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attempts",
        limit_choices_to={"role": "student"},
    )
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.IN_PROGRESS)
    started_at = models.DateTimeField(default=timezone.now)
    finished_at = models.DateTimeField(null=True, blank=True)
    score = models.IntegerField(null=True, blank=True)
    max_score = models.IntegerField(null=True, blank=True)

    ip_address = models.GenericIPAddressField(null=True, blank=True)
    session_key = models.CharField(max_length=40, null=True, blank=True, help_text="To enforce single-device login")

    class Meta:
        indexes = [
            models.Index(fields=["student", "status"]),
            models.Index(fields=["quiz", "status"]),
        ]

    def __str__(self):
        return f"{self.student} – {self.quiz} ({self.status})"


class AttemptQuestion(models.Model):
    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="questions")
    question = models.ForeignKey("quizzes.Question", on_delete=models.PROTECT)
    position = models.PositiveIntegerField()
    choice_order = models.JSONField(default=list)
    started_at = models.DateTimeField(null=True, blank=True)
    deadline = models.DateTimeField(null=True, blank=True)
    answered_at = models.DateTimeField(null=True, blank=True)
    is_correct = models.BooleanField(null=True, blank=True)
    points_awarded = models.IntegerField(null=True, blank=True)

    class Meta:
        ordering = ["position"]
        constraints = [models.UniqueConstraint(fields=["attempt", "question"], name="uniq_attempt_question")]

    def __str__(self):
        return f"{self.attempt_id} pos {self.position}"


class Answer(models.Model):
    attempt_question = models.OneToOneField(AttemptQuestion, on_delete=models.CASCADE, related_name="answer")
    choice = models.ForeignKey("quizzes.Choice", on_delete=models.PROTECT, null=True, blank=True)
    submitted_at = models.DateTimeField(default=timezone.now)


class ResultSnapshot(models.Model):
    attempt = models.OneToOneField(Attempt, on_delete=models.CASCADE, related_name="snapshot")
    payload = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)


class Violation(models.Model):
    """
    A single integrity event recorded during an attempt.
    Logged server-side from POST /attempts/<quiz_id>/violation/ so the student
    cannot forge another student's reg number — the attempt row identifies them.
    """
    class Type(models.TextChoices):
        TAB_SWITCH = "tab_switch", "Tab switched"
        WINDOW_BLUR = "window_blur", "Window lost focus"
        FULLSCREEN_EXIT = "fullscreen_exit", "Exited fullscreen"
        COPY = "copy", "Copy attempt"
        PASTE = "paste", "Paste attempt"
        CONTEXT_MENU = "context_menu", "Right-click"

    attempt = models.ForeignKey(
        Attempt, on_delete=models.CASCADE, related_name="violations",
    )
    violation_type = models.CharField(max_length=20, choices=Type.choices)
    occurred_at = models.DateTimeField(default=timezone.now, db_index=True)
    user_agent = models.CharField(max_length=255, blank=True)
    detail = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["-occurred_at"]
        indexes = [
            models.Index(fields=["attempt", "violation_type"]),
            models.Index(fields=["occurred_at"]),
        ]

    def __str__(self):
        return f"{self.attempt.student.reg_number} — {self.get_violation_type_display()} @ {self.occurred_at:%H:%M:%S}"


class IntegrityPolicy(models.Model):
    """
    Per-quiz anti-cheat policy. Created automatically when a quiz is published,
    editable from the quiz edit page.
    """
    quiz = models.OneToOneField(
        "quizzes.Quiz", on_delete=models.CASCADE, related_name="integrity_policy",
    )
    warn_on_tab_switch = models.BooleanField(default=True)
    require_fullscreen = models.BooleanField(default=False)
    block_copy_paste = models.BooleanField(default=True)
    block_right_click = models.BooleanField(default=True)
    auto_submit_after = models.PositiveIntegerField(
        default=0,
        help_text="Auto-submit after this many tab_switch violations. 0 = never.",
    )

    def __str__(self):
        return f"Policy for {self.quiz.title}"
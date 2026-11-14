import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.db.models import Manager


class AliveManager(Manager):
    """Manager that excludes soft-deleted rows by default."""
    def get_queryset(self):
        return super().get_queryset().filter(deleted_at__isnull=True)


class AllObjectsManager(Manager):
    """Manager that includes everything, including soft-deleted rows."""
    def get_queryset(self):
        return super().get_queryset()

class Quiz(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    title = models.CharField(max_length=200)
    instructions = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="quizzes_owned",
        limit_choices_to={"role": "teacher"},
    )
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.DRAFT)

    availability_start = models.DateTimeField()
    availability_end = models.DateTimeField()

    question_time_seconds = models.PositiveIntegerField(default=30)
    attempt_limit = models.PositiveIntegerField(default=1)
    passing_score_percent = models.PositiveIntegerField(default=50)

    randomize_questions = models.BooleanField(default=False)
    randomize_choices = models.BooleanField(default=False)

    reveal_answers_after = models.DateTimeField(
        null=True, blank=True,
        help_text="Null = reveal immediately after attempt ends.",
    )

    # ---- Waiting room / admin Start ----
    quiz_started_at = models.DateTimeField(
        null=True, blank=True,
        help_text="Set when the teacher/admin presses Start. Students cannot begin "
                  "an attempt until this is set. Null = not yet started.",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True, blank=True)

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    # Managers
    objects = AliveManager()
    all_objects = AllObjectsManager()

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status", "availability_start", "availability_end"]),
            models.Index(fields=["owner", "status"]),
        ]

    def __str__(self):
        return self.title

    @property
    def total_points(self):
        return sum(q.points for q in self.questions.all())

    def clean(self):
        if self.availability_start and self.availability_end and self.availability_start >= self.availability_end:
            raise ValidationError({"availability_end": "Availability end must be after start."})
        if self.question_time_seconds < 5 or self.question_time_seconds > 3600:
            raise ValidationError({"question_time_seconds": "Must be between 5 and 3600 seconds."})
        if self.attempt_limit < 1:
            raise ValidationError({"attempt_limit": "Must be at least 1."})

    def publish_validation_errors(self):
        errors = []
        qs = self.questions.all()
        if not qs.exists():
            errors.append("Quiz must have at least one question.")
        for q in qs:
            if not q.text.strip():
                errors.append(f"Question {q.order} has no text.")
            choices = list(q.choices.all())
            if len(choices) < 2:
                errors.append(f"Question {q.order} needs at least 2 choices.")
            if sum(1 for c in choices if c.is_correct) != 1:
                errors.append(f"Question {q.order} must have exactly one correct answer.")
        return errors

    def can_be_taken_at(self, now=None):
        now = now or timezone.now()
        return (
            self.status == self.Status.PUBLISHED
            and self.availability_start <= now <= self.availability_end
        )

    @property
    def is_started(self):
        return self.quiz_started_at is not None


class Question(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    text = models.TextField()
    points = models.PositiveIntegerField(default=1)
    order = models.PositiveIntegerField(default=0)
    explanation = models.TextField(blank=True)

    deleted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    objects = AliveManager()
    all_objects = AllObjectsManager()

    class Meta:
        ordering = ["order", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["quiz", "order"],
                condition=models.Q(deleted_at__isnull=True),
                name="uniq_active_question_order_per_quiz",
            ),
        ]

    def __str__(self):
        return f"Q{self.order}: {self.text[:50]}"


class Choice(models.Model):
    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]

    def __str__(self):
        return self.text[:60]


class Assignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="assignments")
    classroom = models.ForeignKey(
        "classrooms.Classroom", on_delete=models.CASCADE, null=True, blank=True,
        related_name="quiz_assignments",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True,
        related_name="quiz_assignments", limit_choices_to={"role": "student"},
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(classroom__isnull=False, student__isnull=True)
                    | Q(classroom__isnull=True, student__isnull=False)
                ),
                name="assignment_targets_one",
            )
        ]
        unique_together = [
            ("quiz", "classroom"),
            ("quiz", "student"),
        ]

    def __str__(self):
        target = self.classroom or self.student
        return f"{self.quiz} → {target}"


class WaitingRoomEntry(models.Model):
    """
    A student is 'in the waiting room' for a quiz between the moment they open
    the waiting-room page and the moment they either start the quiz or leave.
    Used to render the live list of reg numbers and to decide who the Start
    button releases.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="waiting_entries")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="waiting_entries",
        limit_choices_to={"role": "student"},
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    left_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["quiz", "student"],
                condition=Q(left_at__isnull=True),
                name="one_active_waiting_entry_per_student_per_quiz",
            ),
        ]
        indexes = [
            models.Index(fields=["quiz", "left_at"]),
        ]
        ordering = ["joined_at"]

    def __str__(self):
        return f"{self.student.reg_number} waiting for {self.quiz.title}"


class BankQuestion(models.Model):
    """
    A reusable question template. Lives independently of any quiz.
    Adding a BankQuestion to a quiz copies its content into a new Question —
    the quiz question is a snapshot, not a live reference.

    Owner-scoped: each teacher sees only their own bank questions.
    """
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bank_questions",
        limit_choices_to={"role": "teacher"},
    )
    text = models.TextField()
    explanation = models.TextField(blank=True)
    points = models.PositiveIntegerField(default=1)
    tags = models.CharField(
        max_length=255, blank=True,
        help_text="Comma-separated tags (e.g. 'algebra, equations, term-1')",
    )
    is_active = models.BooleanField(
        default=True,
        help_text="Inactive questions are hidden from the 'add from bank' picker.",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["owner", "is_active"]),
            models.Index(fields=["owner", "tags"]),
        ]
        verbose_name = "bank question"
        verbose_name_plural = "bank questions"

    def __str__(self):
        return f"[Bank] {self.text[:60]}"

    @property
    def correct_choice(self):
        """The single correct choice for single-answer MC, or None."""
        return self.choices.filter(is_correct=True).first()


class BankChoice(models.Model):
    """
    A choice belonging to a BankQuestion. Mirrors Choice, but scoped to the bank.
    """
    bank_question = models.ForeignKey(
        BankQuestion, on_delete=models.CASCADE, related_name="choices",
    )
    text = models.CharField(max_length=500)
    is_correct = models.BooleanField(default=False)
    order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["order", "id"]
        verbose_name = "bank choice"
        verbose_name_plural = "bank choices"

    def __str__(self):
        return self.text[:60]
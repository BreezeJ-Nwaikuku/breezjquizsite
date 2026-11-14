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
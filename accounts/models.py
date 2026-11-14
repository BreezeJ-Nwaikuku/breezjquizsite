import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class User(AbstractUser):
    class Role(models.TextChoices):
        STUDENT = "student", "Student"
        TEACHER = "teacher", "Teacher"
        ADMIN = "admin", "Administrator"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    reg_number = models.CharField(
        max_length=32, unique=True, null=True, blank=True, db_index=True,
        help_text="Student registration number. Students log in with this.",
    )
    created_by_admin = models.BooleanField(default=False)

    @property
    def is_student(self):
        return self.role == self.Role.STUDENT and not self.is_superuser

    @property
    def is_teacher(self):
        return self.role == self.Role.TEACHER and not self.is_superuser

    @property
    def is_admin(self):
        return self.role == self.Role.ADMIN or self.is_superuser

class StudentAccessToken(models.Model):
    """
    A reusable magic login link for a student. Opening /accounts/join/<token>/
    logs the student in. If the token is revoked (deleted) or regenerated, the
    old link stops working. Tokens never expire by default; the admin can set
    expires_at when generating.
    """
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    student = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="access_tokens",
        limit_choices_to={"role": "student"},
    )
    expires_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["student", "revoked_at"])]

    def is_valid(self):
        if self.revoked_at is not None:
            return False
        if self.expires_at is not None and timezone.now() > self.expires_at:
            return False
        return True

    def __str__(self):
        return f"Token for {self.student.reg_number or self.student.username}"
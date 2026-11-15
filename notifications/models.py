from django.db import models

# Create your models here.
"""
In-app notifications — one row per user-event. Pull-based; users see unread
count and open notifications via the nav bar dropdown.
"""

from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    """
    A single notification for a single user.

    - `verb` is a short sentence shown in the dropdown (e.g., "New quiz available").
    - `target_type` / `target_id` identify the object this notification is about
      (e.g., "quizzes.Quiz", "abc-uuid"). Optional — used for future filtering.
    - `url` is where clicking the notification should go. Optional — if empty,
      the row is a plain informational message.
    - `read_at` is null for unread, set to `timezone.now()` when marked read.
    """

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    verb = models.CharField(max_length=200)
    target_type = models.CharField(max_length=64, blank=True, default="")
    target_id = models.CharField(max_length=64, blank=True, default="")
    url = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "-created_at"]),
            models.Index(fields=["recipient", "read_at"]),
        ]
        verbose_name = "notification"
        verbose_name_plural = "notifications"

    def __str__(self):
        return f"[{self.recipient.username}] {self.verb}"

    @property
    def is_read(self):
        return self.read_at is not None

    def mark_read(self):
        if self.read_at is None:
            self.read_at = timezone.now()
            self.save(update_fields=["read_at"])
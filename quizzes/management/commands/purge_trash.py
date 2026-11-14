"""
Permanently delete soft-deleted quizzes and questions older than N days.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from quizzes.models import Quiz, Question


class Command(BaseCommand):
    help = "Permanently delete soft-deleted items older than N days."

    def add_arguments(self, parser):
        parser.add_argument(
            "--older-than", type=int, default=30,
            help="Delete items that were soft-deleted more than N days ago (default: 30)",
        )

    def handle(self, *args, **options):
        days = options["older_than"]
        cutoff = timezone.now() - timedelta(days=days)

        q_qs = Question.all_objects.filter(deleted_at__lt=cutoff)
        z_qs = Quiz.all_objects.filter(deleted_at__lt=cutoff)

        q_count = q_qs.count()
        z_count = z_qs.count()

        if q_count == 0 and z_count == 0:
            self.stdout.write(self.style.SUCCESS("Nothing to purge."))
            return

        self.stdout.write(f"Purging {z_count} quiz(zes) and {q_count} question(s) older than {days} days.")

        # Questions before quizzes (FK cascade would handle it, but being explicit)
        q_qs.delete()
        z_qs.delete()

        self.stdout.write(self.style.SUCCESS("Purge complete."))
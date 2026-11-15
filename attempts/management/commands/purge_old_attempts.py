"""
Permanently delete completed attempts older than N days.

Usage:
  python manage.py purge_old_attempts --older-than 730               # dry-run
  python manage.py purge_old_attempts --older-than 730 --force       # actually delete

What gets deleted:
  - Attempt rows where status=COMPLETED and finished_at < (now - N days)
  - Cascade deletes: AttemptQuestion, Answer, ResultSnapshot rows for those attempts

What is preserved:
  - AuditLog entries (they have target_id, not FK to Attempt)
  - Quiz, Question, Choice models (quiz structure untouched)
  - Live/in-progress attempts (only completed attempts age out)
  - User accounts (students not affected by attempt purging)

Requires --force. Minimum N is 30 days.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from attempts.models import Attempt, AttemptQuestion, Answer, ResultSnapshot
from audit.models import AuditAction
from audit.services import log as audit_log

class Command(BaseCommand):
    help = "Delete completed attempts older than N days. Requires --force."

    def add_arguments(self, parser):
        parser.add_argument(
            "--older-than", type=int, required=True,
            help="Delete attempts that finished more than N days ago.",
        )
        parser.add_argument(
            "--force", action="store_true",
            help="Actually perform the deletion. Without this, shows what would be deleted.",
        )

    def handle(self, *args, **options):
        days = options["older_than"]
        force = options["force"]

        if days < 30:
            raise CommandError(
                "Refusing to purge attempts younger than 30 days. "
                "Retention policy requires at least 30 days of history."
            )

        cutoff = timezone.now() - timedelta(days=days)

        target_qs = Attempt.objects.filter(
            status=Attempt.Status.COMPLETED,
            finished_at__lt=cutoff,
        )

        count = target_qs.count()
        total_all_time = Attempt.objects.filter(status=Attempt.Status.COMPLETED).count()

        self.stdout.write(f"Cutoff date   : {cutoff.strftime('%Y-%m-%d %H:%M:%S')} ({days} days ago)")
        self.stdout.write(f"Total completed attempts  : {total_all_time}")
        self.stdout.write(f"Attempts older than cutoff: {count}")

        if count == 0:
            self.stdout.write(self.style.SUCCESS("Nothing to delete."))
            return

        # Sample preview
        self.stdout.write("\nSample of attempts to delete:")
        for a in target_qs.select_related("student", "quiz").order_by("-finished_at")[:5]:
            student_label = (a.student.reg_number or a.student.username) if a.student else "?"
            self.stdout.write(
                f"  {a.finished_at:%Y-%m-%d} | {student_label} | "
                f"{a.quiz.title if a.quiz else '?'} | score {a.score}/{a.max_score}"
            )
        if count > 5:
            self.stdout.write(f"  ... and {count - 5} more")

        if not force:
            self.stdout.write(self.style.WARNING(
                f"\nDry-run. Add --force to actually delete {count} attempts "
                f"and their related answers/snapshots."
            ))
            return

        with transaction.atomic():
            deleted = 0
            for a in target_qs:
                a.delete()  # cascade deletes AttemptQuestion, Answer, ResultSnapshot
                deleted += 1

            audit_log(
                action=AuditAction.ATTEMPT_DELETED,
                target_type="attempts.Attempt",
                target_id="",
                target_repr=f"batch purge ({deleted} attempts)",
                metadata={
                    "operation": "purge_old_attempts",
                    "cutoff_date": cutoff.isoformat(),
                    "days_old": days,
                    "attempts_deleted": deleted,
                    "remaining_completed": Attempt.objects.filter(
                        status=Attempt.Status.COMPLETED,
                    ).count(),
                },
            )

        self.stdout.write(self.style.SUCCESS(
            f"\nDeleted {deleted} attempt(s). "
            f"Remaining completed attempts: {Attempt.objects.filter(status=Attempt.Status.COMPLETED).count()}"
        ))
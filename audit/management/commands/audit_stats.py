"""
Quick statistics about the audit log.

Usage:
  python manage.py audit_stats
  python manage.py audit_stats --days 7
"""

from datetime import timedelta
from collections import Counter

from django.core.management.base import BaseCommand
from django.utils import timezone

from audit.models import AuditLog


class Command(BaseCommand):
    help = "Show audit log statistics."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, default=30, help="Window in days (default: 30)")

    def handle(self, *args, **options):
        days = options["days"]
        cutoff = timezone.now() - timedelta(days=days)
        qs = AuditLog.objects.filter(created_at__gte=cutoff)

        total = qs.count()
        self.stdout.write(self.style.MIGRATE_HEADING(
            f"Audit log — last {days} days"
        ))
        self.stdout.write(f"Total entries: {total}")
        self.stdout.write(f"Total all-time: {AuditLog.objects.count()}")
        self.stdout.write("")

        if total == 0:
            return

        # Action breakdown
        self.stdout.write(self.style.MIGRATE_HEADING("By action"))
        action_counts = Counter(qs.values_list("action", flat=True))
        for action, count in sorted(action_counts.items(), key=lambda x: -x[1]):
            self.stdout.write(f"  {count:6d}  {action}")
        self.stdout.write("")

        # Top actors
        self.stdout.write(self.style.MIGRATE_HEADING("Top actors"))
        actors = (
            qs.filter(actor__isnull=False)
            .values_list("actor__username", flat=True)
        )
        actor_counts = Counter(actors)
        for actor, count in sorted(actor_counts.items(), key=lambda x: -x[1])[:10]:
            self.stdout.write(f"  {count:6d}  {actor}")
        self.stdout.write("")

        # Suspicious patterns
        self.stdout.write(self.style.MIGRATE_HEADING("Notable events"))
        failed_logins = qs.filter(action="auth.login.failed").count()
        self.stdout.write(f"  Failed logins: {failed_logins}")
        deletions = qs.filter(action__endswith=".deleted").count()
        self.stdout.write(f"  Deletions    : {deletions}")
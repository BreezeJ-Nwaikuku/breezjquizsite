"""
Delete audit log entries older than a threshold.

Safety:
  - Requires an explicit `--older-than N` argument (days).
  - Requires `--force` for anything > 0 (so a typo doesn't nuke everything).
  - Prints a summary of what will be deleted before doing it.
  - Never deletes the most recent `--keep-recent N` entries regardless of age.
"""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from audit.models import AuditLog


class Command(BaseCommand):
    help = "Delete audit log entries older than N days. Requires --force."

    def add_arguments(self, parser):
        parser.add_argument(
            "--older-than", type=int, required=True,
            help="Delete entries older than N days.",
        )
        parser.add_argument(
            "--keep-recent", type=int, default=100,
            help="Always keep the N most recent entries (default: 100).",
        )
        parser.add_argument(
            "--force", action="store_true",
            help="Actually perform the deletion. Without this, shows what would be deleted.",
        )

    def handle(self, *args, **options):
        days = options["older_than"]
        keep_recent = options["keep_recent"]
        force = options["force"]

        if days < 30 and force:
            raise CommandError(
                "Refusing to purge entries younger than 30 days even with --force. "
                "Audit retention policy requires at least 30 days."
            )

        cutoff = timezone.now() - timedelta(days=days)
        target_qs = AuditLog.objects.filter(created_at__lt=cutoff)

        total_before = AuditLog.objects.count()
        to_delete_count = target_qs.count()

        self.stdout.write(f"Total entries: {total_before}")
        self.stdout.write(f"Cutoff: before {cutoff.strftime('%Y-%m-%d %H:%M:%S')} ({days} days ago)")
        self.stdout.write(f"Entries older than cutoff: {to_delete_count}")

        # Apply keep-recent protection
        if to_delete_count > 0 and total_before - to_delete_count < keep_recent:
            needed = keep_recent - (total_before - to_delete_count)
            self.stdout.write(
                f"Note: --keep-recent {keep_recent} protects the newest {keep_recent} entries."
            )
            self.stdout.write(
                f"      Only {to_delete_count - needed} of {to_delete_count} "
                f"old entries are eligible for deletion."
            )
            if to_delete_count - needed == 0:
                self.stdout.write(self.style.WARNING(
                    f"      All old entries are protected by --keep-recent {keep_recent}. "
                    f"Pass --keep-recent 0 to override."
                ))
                return

            # Exclude the newest `keep_recent` entries from the delete set
            keep_ids = list(
                AuditLog.objects.order_by("-created_at")
                .values_list("id", flat=True)[:keep_recent]
            )
            target_qs = target_qs.exclude(id__in=keep_ids)
            to_delete_count = target_qs.count()
            self.stdout.write(f"Adjusted to-delete count: {to_delete_count}")

        if to_delete_count == 0:
            self.stdout.write(self.style.SUCCESS("Nothing to delete."))
            return

        # Sample preview
        self.stdout.write("\nSample of entries that will be deleted:")
        for e in target_qs.order_by("-created_at")[:5]:
            self.stdout.write(
                f"  {e.created_at:%Y-%m-%d %H:%M} | {e.action} | {e.target_repr}"
            )
        if to_delete_count > 5:
            self.stdout.write(f"  ... and {to_delete_count - 5} more")

        if not force:
            self.stdout.write(self.style.WARNING(
                f"\nDry-run. Add --force to actually delete {to_delete_count} entries."
            ))
            return

        # Perform deletion
        deleted, _ = target_qs.delete()
        self.stdout.write(self.style.SUCCESS(
            f"Deleted {deleted} audit entries. Remaining: {AuditLog.objects.count()}"
        ))
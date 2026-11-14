"""
Export audit log entries to CSV.

Usage:
  python manage.py audit_export
  python manage.py audit_export --days 30
  python manage.py audit_export --from 2026-01-01 --to 2026-06-30
  python manage.py audit_export --action quiz.published
  python manage.py audit_export --actor teacher_a
  python manage.py audit_export --output C:\\reports\\audit.csv
"""

import csv
from datetime import datetime, timedelta
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from audit.models import AuditLog


class Command(BaseCommand):
    help = "Export audit log entries to CSV."

    def add_arguments(self, parser):
        parser.add_argument("--days", type=int, help="Only export entries from the last N days")
        parser.add_argument("--from", dest="date_from", help="Start date (YYYY-MM-DD)")
        parser.add_argument("--to", dest="date_to", help="End date (YYYY-MM-DD)")
        parser.add_argument("--action", help="Filter by action (e.g. quiz.published)")
        parser.add_argument("--actor", help="Filter by actor username")
        parser.add_argument("--output", help="Output file path (default: audit-export-YYYYMMDD-HHMMSS.csv)")

    def handle(self, *args, **options):
        qs = AuditLog.objects.select_related("actor").order_by("-created_at")

        # Date filters
        if options["days"]:
            cutoff = timezone.now() - timedelta(days=options["days"])
            qs = qs.filter(created_at__gte=cutoff)
            self.stdout.write(f"Filter: last {options['days']} days")

        if options["date_from"]:
            try:
                d = datetime.strptime(options["date_from"], "%Y-%m-%d")
                qs = qs.filter(created_at__date__gte=d.date())
                self.stdout.write(f"Filter: from {options['date_from']}")
            except ValueError:
                raise CommandError("--from must be YYYY-MM-DD")

        if options["date_to"]:
            try:
                d = datetime.strptime(options["date_to"], "%Y-%m-%d")
                qs = qs.filter(created_at__date__lte=d.date())
                self.stdout.write(f"Filter: to {options['date_to']}")
            except ValueError:
                raise CommandError("--to must be YYYY-MM-DD")

        if options["action"]:
            qs = qs.filter(action=options["action"])
            self.stdout.write(f"Filter: action={options['action']}")

        if options["actor"]:
            qs = qs.filter(actor__username=options["actor"])
            self.stdout.write(f"Filter: actor={options['actor']}")

        count = qs.count()
        if count == 0:
            self.stdout.write(self.style.WARNING("No entries match the filters."))
            return

        # Output path
        if options["output"]:
            out_path = Path(options["output"])
        else:
            ts = timezone.now().strftime("%Y%m%d-%H%M%S")
            out_path = Path(f"audit-export-{ts}.csv")

        out_path.parent.mkdir(parents=True, exist_ok=True)

        # Write CSV
        with out_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow([
                "created_at", "action", "actor", "actor_role",
                "target_type", "target_id", "target_repr",
                "ip_address", "metadata_json",
            ])
            for entry in qs.iterator():
                actor_label = ""
                actor_role = ""
                if entry.actor:
                    actor_label = entry.actor.reg_number or entry.actor.username
                    actor_role = entry.actor.role
                writer.writerow([
                    entry.created_at.isoformat(),
                    entry.action,
                    actor_label,
                    actor_role,
                    entry.target_type,
                    entry.target_id,
                    entry.target_repr,
                    entry.ip_address or "",
                    str(entry.metadata),
                ])

        self.stdout.write(self.style.SUCCESS(
            f"Exported {count} entries to {out_path.resolve()}"
        ))
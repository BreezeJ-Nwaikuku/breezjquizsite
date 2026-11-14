"""
Tests for the audit management commands.
"""

import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog, AuditAction


class AuditExportCommandTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()
        self.user = User.objects.create_user(
            username="exporter", password="x", role=User.Role.TEACHER,
        )
        for i in range(3):
            AuditLog.objects.create(
                actor=self.user,
                action=AuditAction.QUIZ_PUBLISHED,
                target_type="quizzes.Quiz",
                target_id=f"uuid-{i}",
                target_repr=f"Quiz {i}",
            )

    def test_export_creates_csv(self):
        with TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "export.csv"
            out = io.StringIO()
            call_command("audit_export", output=str(out_path), stdout=out)
            self.assertTrue(out_path.exists())

            with out_path.open(encoding="utf-8") as f:
                rows = list(csv.reader(f))
            # Header + 3 entries
            self.assertEqual(len(rows), 4)
            self.assertEqual(rows[0][0], "created_at")
            # 3 quiz.published rows
            actions = [r[1] for r in rows[1:]]
            self.assertEqual(actions.count("quiz.published"), 3)

    def test_export_filter_by_action(self):
        AuditLog.objects.create(
            action=AuditAction.QUIZ_DELETED,
            target_type="quizzes.Quiz", target_id="x", target_repr="Deleted",
        )
        with TemporaryDirectory() as tmp:
            out_path = Path(tmp) / "filtered.csv"
            call_command(
                "audit_export",
                action="quiz.published",
                output=str(out_path),
                stdout=io.StringIO(),
            )
            with out_path.open(encoding="utf-8") as f:
                rows = list(csv.reader(f))
            # Only the 3 published entries, not the deleted one
            self.assertEqual(len(rows), 4)


class AuditPurgeCommandTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()

    def test_purge_requires_force(self):
        old = AuditLog.objects.create(
            action=AuditAction.QUIZ_CREATED,
            target_type="quizzes.Quiz", target_id="old", target_repr="Old",
        )
        AuditLog.objects.filter(pk=old.pk).update(
            created_at=timezone.now() - timedelta(days=400)
        )
        before = AuditLog.objects.count()

        # No --force → no deletion (dry-run prints but doesn't delete).
        # keep_recent=0 disables the "always keep last N" safety, which
        # would otherwise protect our single old entry.
        call_command(
            "audit_purge", older_than=365, keep_recent=0,
            stdout=io.StringIO(),
        )
        self.assertEqual(AuditLog.objects.count(), before)

        # With --force → deletion actually happens
        call_command(
            "audit_purge", older_than=365, keep_recent=0, force=True,
            stdout=io.StringIO(),
        )
        self.assertEqual(AuditLog.objects.count(), before - 1)

class AuditStatsCommandTests(TestCase):
    def test_stats_runs_without_error(self):
        out = io.StringIO()
        call_command("audit_stats", stdout=out)
        self.assertIn("Audit log", out.getvalue())
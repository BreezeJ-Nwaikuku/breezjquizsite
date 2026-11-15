"""
Tests for data retention commands.
"""

from datetime import timedelta
from io import StringIO
import re

from django.core.management import call_command
from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz
from attempts.models import Attempt


class AnonymizeStudentTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_anon", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="student_to_anon", password="x",
            role=User.Role.STUDENT, reg_number="REG_ANON",
            first_name="Alice", last_name="Okafor",
            email="alice@example.com",
        )

    def test_dry_run_does_not_change_data(self):
        out = StringIO()
        call_command(
            "anonymize_student", reg_number="REG_ANON", stdout=out,
        )
        self.student.refresh_from_db()
        self.assertEqual(self.student.username, "student_to_anon")
        self.assertEqual(self.student.reg_number, "REG_ANON")
        self.assertIn("Dry-run", out.getvalue())

    def test_force_anonymizes(self):
        out = StringIO()
        call_command(
            "anonymize_student", reg_number="REG_ANON", force=True, stdout=out,
        )
        self.student.refresh_from_db()

        # Username and reg number changed to anon form
        self.assertTrue(self.student.username.startswith("anon-"))
        self.assertTrue(self.student.reg_number.startswith("ANON-"))

        # PII cleared
        self.assertEqual(self.student.first_name, "")
        self.assertEqual(self.student.last_name, "")
        self.assertEqual(self.student.email, "")

        # Cannot log in
        self.assertFalse(self.student.is_active)

    def test_missing_identifier_rejected(self):
        with self.assertRaises(Exception):
            call_command("anonymize_student", stdout=StringIO())

    def test_unknown_student_rejected(self):
        with self.assertRaises(Exception):
            call_command(
                "anonymize_student", reg_number="DOES-NOT-EXIST",
                force=True, stdout=StringIO(),
            )


class PurgeOldAttemptsTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_purge", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="s_purge", password="x",
            role=User.Role.STUDENT, reg_number="REG_PURGE",
        )
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Purge Quiz",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )

    def _make_attempt(self, days_old):
        now = timezone.now()
        return Attempt.objects.create(
            student=self.student, quiz=self.quiz,
            status=Attempt.Status.COMPLETED,
            score=5, max_score=10,
            started_at=now - timedelta(days=days_old + 1),
            finished_at=now - timedelta(days=days_old),
        )

    def test_dry_run_keeps_attempts(self):
        a = self._make_attempt(days_old=400)
        call_command(
            "purge_old_attempts", older_than=365, stdout=StringIO(),
        )
        self.assertTrue(Attempt.objects.filter(pk=a.pk).exists())

    def test_force_deletes_old_attempts(self):
        old = self._make_attempt(days_old=400)
        new = self._make_attempt(days_old=10)

        call_command(
            "purge_old_attempts", older_than=365, force=True, stdout=StringIO(),
        )

        # Old attempt gone, new attempt kept
        self.assertFalse(Attempt.objects.filter(pk=old.pk).exists())
        self.assertTrue(Attempt.objects.filter(pk=new.pk).exists())

    def test_30_day_floor(self):
        with self.assertRaises(Exception):
            call_command(
                "purge_old_attempts", older_than=20, force=True,
                stdout=StringIO(),
            )
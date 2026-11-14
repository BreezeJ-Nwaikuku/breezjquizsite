"""
Access control tests for the audit log viewer.
"""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog, AuditAction
from quizzes.models import Quiz


class AuditViewAccessTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()

        self.admin = User.objects.create_user(
            username="admin_user", password="x",
            role=User.Role.ADMIN, is_staff=True, is_superuser=True,
        )
        self.teacher_a = User.objects.create_user(
            username="teacher_a", password="x", role=User.Role.TEACHER,
        )
        self.teacher_b = User.objects.create_user(
            username="teacher_b", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="student1", password="x",
            role=User.Role.STUDENT, reg_number="REG_001",
        )

        self.quiz_a = Quiz.objects.create(
            owner=self.teacher_a, title="Quiz A",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )
        self.quiz_b = Quiz.objects.create(
            owner=self.teacher_b, title="Quiz B",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )

        # Create a log entry for each teacher's action
        self.log_a = AuditLog.objects.create(
            actor=self.teacher_a,
            action=AuditAction.QUIZ_PUBLISHED,
            target_type="quizzes.Quiz", target_id=str(self.quiz_a.pk),
            target_repr="Quiz A",
        )
        self.log_b = AuditLog.objects.create(
            actor=self.teacher_b,
            action=AuditAction.QUIZ_PUBLISHED,
            target_type="quizzes.Quiz", target_id=str(self.quiz_b.pk),
            target_repr="Quiz B",
        )

    def test_student_cannot_access(self):
        self.client.force_login(self.student)
        r = self.client.get(reverse("audit:list"))
        self.assertEqual(r.status_code, 403)

    def test_anonymous_redirected(self):
        r = self.client.get(reverse("audit:list"))
        self.assertIn(r.status_code, (302, 301))
        self.assertIn("/accounts/login/", r["Location"])

    def test_admin_sees_everything(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("audit:list"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Quiz A")
        self.assertContains(r, "Quiz B")

    def test_teacher_sees_only_own(self):
        self.client.force_login(self.teacher_a)
        r = self.client.get(reverse("audit:list"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Quiz A")
        self.assertNotContains(r, "Quiz B")

    def test_teacher_search_scoped(self):
        # Teacher A searching for "Quiz B" should NOT find it
        self.client.force_login(self.teacher_a)
        r = self.client.get(reverse("audit:list"), {"q": "Quiz B"})
        self.assertEqual(r.status_code, 200)
        # The search box echoes the query back, so we check the results
        # instead — the empty state message proves no rows matched.
        self.assertContains(r, "No audit entries yet")
        # Also verify Quiz B's UUID doesn't appear anywhere in the results
        self.assertNotContains(r, str(self.quiz_b.pk))
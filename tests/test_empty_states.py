"""
Tests that empty states use the shared include and have CTAs where expected.
"""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User


class EmptyStateTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            username="empty_student", password="x",
            role=User.Role.STUDENT, reg_number="REG_EMPTY",
        )
        self.teacher = User.objects.create_user(
            username="empty_teacher", password="x", role=User.Role.TEACHER,
        )

    def test_student_dashboard_empty_state(self):
        """Fresh student dashboard shows the quiz empty state."""
        self.client.force_login(self.student)
        r = self.client.get(reverse("reports:dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'data-testid="empty-state"')
        self.assertContains(r, 'When your teacher publishes a quiz, it will appear here.')
        self.assertContains(r, 'No attempts yet')

    def test_teacher_dashboard_empty_state(self):
        """Fresh teacher dashboard shows quiz empty state with CTA."""
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("reports:dashboard"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'data-testid="empty-state"')
        self.assertContains(r, 'No quizzes yet')
        # CTA should be present
        self.assertContains(r, 'Create a quiz')
        self.assertContains(r, reverse("quizzes:create"))

    def test_trash_empty_state(self):
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:trash"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'data-testid="empty-state"')
        self.assertContains(r, 'Trash is empty')
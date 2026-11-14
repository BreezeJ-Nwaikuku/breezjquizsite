"""
Tests for the confirmation modal's presence and wiring.
"""

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from accounts.models import User
from quizzes.models import Quiz


class ConfirmModalPresenceTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_cm", password="x", role=User.Role.TEACHER,
        )
        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="CM Test",
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
        )

    def test_base_template_has_modal_dialog(self):
        """The <dialog> element should be in every page's HTML."""
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:edit", args=[self.quiz.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'id="confirm-modal"')
        self.assertContains(r, 'data-confirm-cancel')
        self.assertContains(r, 'data-confirm-ok')

    def test_archive_form_has_data_confirm(self):
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:edit", args=[self.quiz.pk]))
        self.assertContains(r, 'data-confirm="Archive this quiz?"')

    def test_unpublish_form_has_data_confirm(self):
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:edit", args=[self.quiz.pk]))
        self.assertContains(r, 'data-confirm="Unpublish this quiz?"')

    def test_confirm_modal_js_exists(self):
        import os
        from django.conf import settings
        js_path = settings.BASE_DIR / "static" / "js" / "confirm-modal.js"
        self.assertTrue(js_path.exists(), "confirm-modal.js must exist")
        content = js_path.read_text(encoding="utf-8")
        self.assertIn("data-confirm", content)
        self.assertIn("showModal", content)
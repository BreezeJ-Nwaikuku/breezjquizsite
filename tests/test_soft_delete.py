from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz, Question
from quizzes.services import soft_delete_quiz, restore_quiz


class SoftDeleteTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_sd", password="x", role=User.Role.TEACHER,
        )
        self.other = User.objects.create_user(
            username="t_sd_other", password="x", role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username="admin_sd", password="x", role=User.Role.ADMIN,
            is_staff=True, is_superuser=True,
        )
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Soft Delete Test",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )

    def test_soft_delete_hides_from_normal_queryset(self):
        soft_delete_quiz(self.quiz, self.teacher)
        # Not visible in default objects manager
        self.assertFalse(Quiz.objects.filter(pk=self.quiz.pk).exists())
        # But visible in all_objects
        self.assertTrue(Quiz.all_objects.filter(pk=self.quiz.pk).exists())

    def test_restore_makes_it_visible_again(self):
        soft_delete_quiz(self.quiz, self.teacher)
        restore_quiz(self.quiz, self.teacher)
        self.assertTrue(Quiz.objects.filter(pk=self.quiz.pk).exists())

    def test_non_owner_cannot_delete(self):
        from django.core.exceptions import PermissionDenied
        with self.assertRaises(PermissionDenied):
            soft_delete_quiz(self.quiz, self.other)

    def test_admin_can_delete_any(self):
        soft_delete_quiz(self.quiz, self.admin)  # should not raise
        self.assertFalse(Quiz.objects.filter(pk=self.quiz.pk).exists())

    def test_delete_view_redirects(self):
        self.client.force_login(self.teacher)
        r = self.client.post(reverse("quizzes:delete", args=[self.quiz.pk]))
        self.assertIn(r.status_code, (301, 302))
        self.assertFalse(Quiz.objects.filter(pk=self.quiz.pk).exists())

    def test_trash_page_shows_deleted(self):
        soft_delete_quiz(self.quiz, self.teacher)
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:trash"))
        self.assertContains(r, "Soft Delete Test")

    def test_restore_view(self):
        soft_delete_quiz(self.quiz, self.teacher)
        self.client.force_login(self.teacher)
        self.client.post(reverse("quizzes:restore", args=[self.quiz.pk]))
        self.assertTrue(Quiz.objects.filter(pk=self.quiz.pk).exists())
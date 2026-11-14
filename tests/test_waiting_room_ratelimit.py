"""
Tests for the waiting-room poll rate limiter.
"""

from datetime import timedelta

from django.test import TestCase
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz, Question, Choice, Assignment


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()   # reset rate limit counters between tests
        self.teacher = User.objects.create_user(
            username="t_rl", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="s_rl", password="x",
            role=User.Role.STUDENT, reg_number="REG_910",
        )
        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="RL Test",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
            quiz_started_at=now,
        )
        Assignment.objects.create(quiz=self.quiz, student=self.student)
        self.url = reverse("attempts:waiting_room_status", args=[self.quiz.pk])

    def test_first_60_requests_pass(self):
        self.client.force_login(self.student)
        for i in range(60):
            r = self.client.get(self.url)
            self.assertEqual(r.status_code, 200, f"Request {i+1} should succeed")

    def test_61st_request_blocked(self):
        self.client.force_login(self.student)
        for _ in range(60):
            self.client.get(self.url)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 429)
        self.assertIn("Retry-After", r.headers)
        self.assertEqual(r.headers["Retry-After"], "60")
        data = r.json()
        self.assertEqual(data["error"], "rate_limited")

    def test_different_users_have_separate_limits(self):
        other = User.objects.create_user(
            username="s_rl_2", password="x",
            role=User.Role.STUDENT, reg_number="REG_911",
        )
        Assignment.objects.create(quiz=self.quiz, student=other)

        # Student 1 exhausts their limit
        self.client.force_login(self.student)
        for _ in range(60):
            self.client.get(self.url)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 429)

        # Student 2 still works
        self.client.force_login(other)
        r = self.client.get(self.url)
        self.assertEqual(r.status_code, 200)
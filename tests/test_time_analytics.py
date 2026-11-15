"""
Tests for per-attempt time analytics.
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz, Question, Choice, Assignment
from attempts.models import Attempt, AttemptQuestion, Answer
from attempts.services import compute_time_analytics


class TimeAnalyticsTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_ta", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="s_ta", password="x",
            role=User.Role.STUDENT, reg_number="REG_TA",
        )

        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Time Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
            question_time_seconds=30,
            attempt_limit=1,
            quiz_started_at=now,
        )
        for i in range(3):
            q = Question.objects.create(quiz=self.quiz, text=f"Q{i+1}", order=i, points=1)
            Choice.objects.create(question=q, text="A", is_correct=True, order=1)
            Choice.objects.create(question=q, text="B", is_correct=False, order=2)
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def _make_attempt_with_times(self, timings):
        """timings is a list of seconds per question (None = unanswered)."""
        from django.utils import timezone
        now = timezone.now()
        attempt = Attempt.objects.create(
            student=self.student, quiz=self.quiz,
            status=Attempt.Status.COMPLETED, started_at=now,
        )
        for pos, secs in enumerate(timings):
            q = self.quiz.questions.get(order=pos)
            aq = AttemptQuestion.objects.create(
                attempt=attempt, question=q, position=pos,
                started_at=now,
            )
            if secs is not None:
                aq.answered_at = now + timedelta(seconds=secs)
                aq.save(update_fields=["answered_at"])
        return attempt

    def test_empty_attempt_returns_not_taken(self):
        attempt = Attempt.objects.create(
            student=self.student, quiz=self.quiz,
            status=Attempt.Status.COMPLETED,
        )
        result = compute_time_analytics(attempt)
        self.assertEqual(result["total_seconds"], 0)
        self.assertEqual(result["pacing_label"], "Not taken")

    def test_normal_pacing(self):
        attempt = self._make_attempt_with_times([10, 12, 8])
        result = compute_time_analytics(attempt)
        self.assertEqual(result["total_seconds"], 30)
        self.assertAlmostEqual(result["avg_seconds"], 10.0, places=1)
        self.assertEqual(result["pacing_label"], "Adequately paced")
        self.assertEqual(len(result["per_question"]), 3)

    def test_over_time_detection(self):
        # Q2 spent 45s (over 30s allowed)
        attempt = self._make_attempt_with_times([10, 45, 10])
        result = compute_time_analytics(attempt)
        q2 = result["per_question"][1]
        self.assertTrue(q2["over_time"])
        # Pacing label should reflect struggle (1/3 = 33%, not enough for 40% threshold)
        # So it falls back to "Mixed pace"
        self.assertIn(result["pacing_label"], ["Mixed pace", "Struggled with the timer"])

    def test_rushed_detection(self):
        # All questions answered in < 3s
        attempt = self._make_attempt_with_times([1, 2, 1])
        result = compute_time_analytics(attempt)
        for q in result["per_question"]:
            self.assertTrue(q["rushed"])
        self.assertEqual(result["pacing_label"], "Rushed")

    def test_slowest_question_identified(self):
        attempt = self._make_attempt_with_times([5, 25, 10])
        result = compute_time_analytics(attempt)
        self.assertEqual(result["slowest_position"], 2)
        self.assertEqual(result["slowest_seconds"], 25.0)

    def test_unanswered_skipped_from_slowest(self):
        attempt = self._make_attempt_with_times([10, None, 5])
        result = compute_time_analytics(attempt)
        # Q2 is unanswered, so slowest should be Q1 (10s)
        self.assertEqual(result["slowest_position"], 1)
        self.assertTrue(result["per_question"][1]["unanswered"])
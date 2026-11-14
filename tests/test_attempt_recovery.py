"""
Tests for attempt recovery after disconnect.
"""

from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz, Question, Choice, Assignment
from attempts.models import Attempt, AttemptQuestion
from attempts.services import build_attempt, start_current_question, check_and_recover
from audit.models import AuditLog, AuditAction


def make_quiz(teacher, seconds=30):
    now = timezone.now()
    q = Quiz.objects.create(
        owner=teacher, title="Recovery Test",
        status=Quiz.Status.PUBLISHED,
        availability_start=now - timedelta(hours=1),
        availability_end=now + timedelta(hours=1),
        question_time_seconds=seconds,
        attempt_limit=1,
        quiz_started_at=now,
    )
    qq = Question.objects.create(quiz=q, text="Q1", order=1, points=1)
    Choice.objects.create(question=qq, text="A", is_correct=True, order=1)
    Choice.objects.create(question=qq, text="B", is_correct=False, order=2)
    return q


@override_settings(QUIZ_RECOVERY_GRACE_SECONDS=90, QUIZ_RECOVERY_EXTENSION_SECONDS=60)
class RecoveryTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()
        self.teacher = User.objects.create_user(
            username="rt", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="rs", password="x",
            role=User.Role.STUDENT, reg_number="REG_900",
        )
        self.quiz = make_quiz(self.teacher, seconds=30)
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def _start_attempt(self):
        a = build_attempt(self.student, self.quiz)
        aq = a.questions.first()
        start_current_question(aq, self.quiz)
        return a, aq

    def test_no_recovery_needed_before_deadline(self):
        a, aq = self._start_attempt()
        # Deadline is 30s in future — should return ("ok", None)
        state, _ = check_and_recover(a, aq)
        self.assertEqual(state, "ok")

    def test_recovery_within_grace_window(self):
        a, aq = self._start_attempt()
        # Simulate 20 seconds past deadline
        aq.deadline = timezone.now() - timedelta(seconds=20)
        aq.save(update_fields=["deadline"])
        original_deadline = aq.deadline

        state, new_deadline = check_and_recover(a, aq)
        self.assertEqual(state, "recovered")
        self.assertIsNotNone(new_deadline)
        self.assertGreater(new_deadline, original_deadline)

        # Verify the deadline was persisted
        aq.refresh_from_db()
        self.assertEqual(aq.deadline, new_deadline)

        # Verify the recovery was audit-logged
        self.assertTrue(
            AuditLog.objects.filter(action=AuditAction.ATTEMPT_RECOVERED).exists()
        )

    def test_recovery_refused_after_grace_window(self):
        a, aq = self._start_attempt()
        # Simulate 100 seconds past deadline (grace = 90)
        aq.deadline = timezone.now() - timedelta(seconds=100)
        aq.save(update_fields=["deadline"])

        state, _ = check_and_recover(a, aq)
        self.assertEqual(state, "expired")

        # No audit entry for expiration (this is a normal failure, not a recovery)
        # — but the view will later call submit_answer(None) which is a different log
        self.assertFalse(
            AuditLog.objects.filter(action=AuditAction.ATTEMPT_RECOVERED).exists()
        )

    def test_recovery_only_happens_once(self):
        a, aq = self._start_attempt()
        aq.deadline = timezone.now() - timedelta(seconds=20)
        aq.save(update_fields=["deadline"])

        state1, _ = check_and_recover(a, aq)
        self.assertEqual(state1, "recovered")

        # Second call within the same question should be "ok" (deadline now in future)
        aq.refresh_from_db()
        state2, _ = check_and_recover(a, aq)
        self.assertEqual(state2, "ok")
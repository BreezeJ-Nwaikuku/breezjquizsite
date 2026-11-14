"""
Tests for per-question analytics computation.
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz, Question, Choice, Assignment
from attempts.models import Attempt, AttemptQuestion, Answer
from attempts.services import build_attempt, submit_answer, finalize_attempt
from quizzes.services import compute_question_analytics


class AnalyticsComputationTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_an", password="x", role=User.Role.TEACHER,
        )
        self.student_a = User.objects.create_user(
            username="sa", password="x", role=User.Role.STUDENT, reg_number="REG_A",
        )
        self.student_b = User.objects.create_user(
            username="sb", password="x", role=User.Role.STUDENT, reg_number="REG_B",
        )

        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Analytics Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
            question_time_seconds=30,
            attempt_limit=1,
            quiz_started_at=now,
        )

        # Q1 — everyone gets right
        self.q1 = Question.objects.create(quiz=self.quiz, text="Q1", order=1, points=1)
        self.q1_correct = Choice.objects.create(question=self.q1, text="Q1 correct", is_correct=True, order=1)
        Choice.objects.create(question=self.q1, text="Q1 wrong", is_correct=False, order=2)

        # Q2 — half wrong
        self.q2 = Question.objects.create(quiz=self.quiz, text="Q2", order=2, points=1)
        self.q2_correct = Choice.objects.create(question=self.q2, text="Q2 correct", is_correct=True, order=1)
        self.q2_wrong = Choice.objects.create(question=self.q2, text="Q2 wrong", is_correct=False, order=2)

        Assignment.objects.create(quiz=self.quiz, student=self.student_a)
        Assignment.objects.create(quiz=self.quiz, student=self.student_b)

    def _take_attempt(self, student, answers):
        """Take an attempt with the given {position: choice} mapping."""
        a = build_attempt(student, self.quiz)
        for aq in a.questions.order_by("position"):
            choice = answers.get(aq.position)
            submit_answer(student, a.id, aq.id, choice.id if choice else None)
        finalize_attempt(a)
        return a

    def test_analytics_no_attempts(self):
        self.assertEqual(compute_question_analytics(self.quiz), [])

    def test_analytics_per_question_rates(self):
        # Student A: both correct
        self._take_attempt(self.student_a, {
            0: self.q1_correct,
            1: self.q2_correct,
        })
        # Student B: Q1 correct, Q2 wrong
        self._take_attempt(self.student_b, {
            0: self.q1_correct,
            1: self.q2_wrong,
        })

        analytics = compute_question_analytics(self.quiz)
        self.assertEqual(len(analytics), 2)

        # Q1: 2/2 correct = 100%
        self.assertEqual(analytics[0]["correct_rate"], 1.0)
        self.assertEqual(analytics[0]["correct_count"], 2)
        self.assertEqual(analytics[0]["total_attempts"], 2)

        # Q2: 1/2 correct = 50%
        self.assertEqual(analytics[1]["correct_rate"], 0.5)
        self.assertEqual(analytics[1]["correct_count"], 1)
        self.assertEqual(analytics[1]["incorrect_count"], 1)

    def test_choice_distribution(self):
        self._take_attempt(self.student_a, {0: self.q1_correct, 1: self.q2_correct})
        self._take_attempt(self.student_b, {0: self.q1_correct, 1: self.q2_wrong})

        analytics = compute_question_analytics(self.quiz)
        q2 = analytics[1]

        dist = {c["choice"].id: c["count"] for c in q2["choice_distribution"]}
        self.assertEqual(dist[self.q2_correct.id], 1)
        self.assertEqual(dist[self.q2_wrong.id], 1)

        def test_unanswered_counted(self):
            # Student A answers both correctly
            a = build_attempt(self.student_a, self.quiz)
            for aq in a.questions.order_by("position"):
                correct_choice = aq.question.choices.get(is_correct=True)
                submit_answer(self.student_a, a.id, aq.id, correct_choice.id)
            finalize_attempt(a)

            # Student B takes the attempt but submits None for every question
            # (simulating the timer expiring without an answer)
            b = build_attempt(self.student_b, self.quiz)
            for aq in b.questions.order_by("position"):
                submit_answer(self.student_b, b.id, aq.id, None)
            finalize_attempt(b)

            analytics = compute_question_analytics(self.quiz)
            q1 = analytics[0]

            # Q1: A correct, B unanswered
            self.assertEqual(q1["total_attempts"], 2)
            self.assertEqual(q1["correct_count"], 1)
            self.assertEqual(q1["unanswered_count"], 1)


class AnalyticsViewTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_v", password="x", role=User.Role.TEACHER,
        )
        self.other = User.objects.create_user(
            username="t_v_o", password="x", role=User.Role.TEACHER,
        )
        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="View Test",
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
        )

    def test_owner_can_view(self):
        self.client.force_login(self.teacher)
        r = self.client.get(f"/quizzes/{self.quiz.pk}/analytics/")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "View Test")

    def test_non_owner_403(self):
        self.client.force_login(self.other)
        r = self.client.get(f"/quizzes/{self.quiz.pk}/analytics/")
        self.assertEqual(r.status_code, 403)
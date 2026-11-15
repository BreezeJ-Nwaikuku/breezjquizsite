"""
Tests for dashboard statistics.
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from django.core.cache import cache

from accounts.models import User
from classrooms.models import Classroom, ClassMembership
from quizzes.models import Quiz, Question, Choice, Assignment
from attempts.models import Attempt
from reports.services import (
    get_student_dashboard_stats,
    get_teacher_dashboard_stats,
)


class StudentDashboardStatsTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_ds", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="s_ds", password="x", role=User.Role.STUDENT, reg_number="REG_DS",
        )

        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="DS Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
            quiz_started_at=now,
        )
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def test_empty_student_stats(self):
        stats = get_student_dashboard_stats(self.student)
        self.assertEqual(stats["available_count"], 1)
        self.assertEqual(stats["in_progress_count"], 0)
        self.assertEqual(stats["term_attempt_count"], 0)
        self.assertIsNone(stats["term_avg_pct"])
        self.assertIsNone(stats["best_pct"])

    def test_stats_with_completed_attempts(self):
        # Create two completed attempts with different scores
        for score in (3, 4):
            Attempt.objects.create(
                student=self.student, quiz=self.quiz,
                status=Attempt.Status.COMPLETED,
                score=score, max_score=5,
                finished_at=timezone.now(),
            )
        stats = get_student_dashboard_stats(self.student)
        self.assertEqual(stats["term_attempt_count"], 2)
        # Average of 3/5 and 4/5 = 70%
        self.assertEqual(stats["term_avg_pct"], 70)
        # Best is 4/5 = 80%
        self.assertEqual(stats["best_pct"], 80)


class TeacherDashboardStatsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.teacher = User.objects.create_user(
            username="t_tds", password="x", role=User.Role.TEACHER,
        )
        self.student1 = User.objects.create_user(
            username="s1_tds", password="x", role=User.Role.STUDENT, reg_number="REG_T1",
        )
        self.student2 = User.objects.create_user(
            username="s2_tds", password="x", role=User.Role.STUDENT, reg_number="REG_T2",
        )

        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="TDS Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
            quiz_started_at=now,
        )

    def test_empty_teacher_stats(self):
        stats = get_teacher_dashboard_stats(self.teacher)
        self.assertEqual(stats["live_quizzes"], 1)
        self.assertEqual(stats["attempts_today"], 0)
        self.assertEqual(stats["struggling_count"], 0)

    def test_struggling_student_detected(self):
        # Student1 gets 1/5 = 20% (struggling)
        Attempt.objects.create(
            student=self.student1, quiz=self.quiz,
            status=Attempt.Status.COMPLETED,
            score=1, max_score=5,
            started_at=timezone.now(),
            finished_at=timezone.now(),
        )
        # Student2 gets 4/5 = 80% (not struggling)
        Attempt.objects.create(
            student=self.student2, quiz=self.quiz,
            status=Attempt.Status.COMPLETED,
            score=4, max_score=5,
            started_at=timezone.now(),
            finished_at=timezone.now(),
        )
        stats = get_teacher_dashboard_stats(self.teacher)
        self.assertEqual(stats["attempts_today"], 2)
        self.assertEqual(stats["struggling_count"], 1)
        self.assertEqual(stats["struggling_top3"][0]["reg_number"], "REG_T1")
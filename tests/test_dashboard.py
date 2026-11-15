"""
Tests for dashboard computations.
"""

from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from quizzes.models import Quiz, Question, Choice, Assignment
from classrooms.models import Classroom, ClassMembership
from attempts.models import Attempt
from reports.services import compute_student_dashboard, compute_teacher_dashboard


class StudentDashboardTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_dash", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="s_dash", password="x",
            role=User.Role.STUDENT, reg_number="REG_DASH",
        )
        self.classroom = Classroom.objects.create(name="Class Dash", teacher=self.teacher)
        ClassMembership.objects.create(classroom=self.classroom, student=self.student)

        now = timezone.now()
        self.quiz_open = Quiz.objects.create(
            owner=self.teacher, title="Open Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
        )
        Assignment.objects.create(quiz=self.quiz_open, classroom=self.classroom)

        self.quiz_upcoming = Quiz.objects.create(
            owner=self.teacher, title="Upcoming Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now + timedelta(hours=2),
            availability_end=now + timedelta(hours=4),
        )
        Assignment.objects.create(quiz=self.quiz_upcoming, classroom=self.classroom)

    def test_available_count(self):
        dash = compute_student_dashboard(self.student)
        self.assertEqual(dash["available_count"], 1)  # Only the open one

    def test_upcoming_quiz(self):
        dash = compute_student_dashboard(self.student)
        self.assertEqual(len(dash["upcoming"]), 1)
        self.assertEqual(dash["upcoming"][0].title, "Upcoming Quiz")

    def test_empty_student(self):
        new_student = User.objects.create_user(
            username="s_empty", password="x",
            role=User.Role.STUDENT, reg_number="REG_EMPTY_D",
        )
        dash = compute_student_dashboard(new_student)
        self.assertEqual(dash["available_count"], 0)
        self.assertEqual(dash["completed_count"], 0)
        self.assertIsNone(dash["average_score_pct"])
        self.assertEqual(dash["overdue_count"], 0)


class TeacherDashboardTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_dt", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="s_dt", password="x",
            role=User.Role.STUDENT, reg_number="REG_DT",
        )
        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Dashboard Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
            passing_score_percent=50,
        )
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def test_empty_teacher(self):
        new_teacher = User.objects.create_user(
            username="t_empty", password="x", role=User.Role.TEACHER,
        )
        dash = compute_teacher_dashboard(new_teacher)
        self.assertEqual(dash["live_quiz_count"], 0)
        self.assertEqual(dash["attempts_today"], 0)
        self.assertEqual(dash["below_passing_count"], 0)

    def test_live_quiz_count(self):
        dash = compute_teacher_dashboard(self.teacher)
        self.assertEqual(dash["live_quiz_count"], 1)

    def test_student_below_passing_shows(self):
        # Create a completed attempt scoring 2/5 (40%)
        attempt = Attempt.objects.create(
            student=self.student, quiz=self.quiz,
            status=Attempt.Status.COMPLETED,
            score=2, max_score=5,
            started_at=timezone.now() - timedelta(minutes=5),
            finished_at=timezone.now(),
        )
        dash = compute_teacher_dashboard(self.teacher)
        self.assertEqual(dash["below_passing_count"], 1)
        self.assertEqual(dash["students_needing_attention"][0]["student"].id, self.student.id)
        self.assertAlmostEqual(dash["students_needing_attention"][0]["score_pct"], 40.0, places=0)
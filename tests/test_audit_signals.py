"""
Verify that audit signals fire for the actions we care about.
"""
from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from audit.models import AuditLog, AuditAction
from classrooms.models import Classroom
from quizzes.models import Quiz, Question, Choice, Assignment


class QuizAuditTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()
        self.teacher = User.objects.create_user(
            username="teacher_audit", password="x", role=User.Role.TEACHER,
        )

    def test_quiz_creation_logged(self):
        q = Quiz.objects.create(
            owner=self.teacher, title="Test Quiz",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.QUIZ_CREATED, target_id=str(q.pk),
            ).exists()
        )

    def test_quiz_publish_logged(self):
        q = Quiz.objects.create(
            owner=self.teacher, title="Test Quiz",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )
        q.status = "published"
        q.save()

        entry = AuditLog.objects.filter(
            action=AuditAction.QUIZ_PUBLISHED, target_id=str(q.pk),
        ).first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.metadata["from_status"], "draft")
        self.assertEqual(entry.metadata["to_status"], "published")

    def test_quiz_delete_logged(self):
        q = Quiz.objects.create(
            owner=self.teacher, title="Delete Me",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )
        q_id = q.pk
        q.delete()
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.QUIZ_DELETED, target_id=str(q_id),
            ).exists()
        )


class QuestionAuditTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()
        self.teacher = User.objects.create_user(
            username="t2", password="x", role=User.Role.TEACHER,
        )
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Q",
            availability_start=timezone.now() - timedelta(hours=1),
            availability_end=timezone.now() + timedelta(hours=1),
        )

    def test_question_created_logged(self):
        qq = Question.objects.create(quiz=self.quiz, text="?", order=1)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.QUESTION_CREATED, target_id=str(qq.pk),
            ).exists()
        )

    def test_question_deleted_logged(self):
        qq = Question.objects.create(quiz=self.quiz, text="?", order=1)
        qq_id = qq.pk
        qq.delete()
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.QUESTION_DELETED, target_id=str(qq_id),
            ).exists()
        )


class ClassroomAuditTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()
        self.teacher = User.objects.create_user(
            username="t3", password="x", role=User.Role.TEACHER,
        )

    def test_classroom_created_logged(self):
        c = Classroom.objects.create(name="Test Class", teacher=self.teacher)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.CLASSROOM_CREATED, target_id=str(c.pk),
            ).exists()
        )


class AuthAuditTests(TestCase):
    def setUp(self):
        AuditLog.objects.all().delete()
        self.user = User.objects.create_user(
            username="logintest", password="correct-pass-123", role=User.Role.TEACHER,
        )

    def test_login_success_logged(self):
        self.client.post("/accounts/login/", {
            "username": "logintest", "password": "correct-pass-123",
        })
        self.assertTrue(
            AuditLog.objects.filter(action=AuditAction.LOGIN_SUCCESS).exists()
        )

    def test_login_failure_logged(self):
        self.client.post("/accounts/login/", {
            "username": "logintest", "password": "wrong",
        })
        entry = AuditLog.objects.filter(action=AuditAction.LOGIN_FAILED).first()
        self.assertIsNotNone(entry)
        self.assertEqual(entry.metadata["username_attempted"], "logintest")
        # Ensure the password is NOT in the metadata or anywhere
        for val in (entry.metadata or {}).values():
            self.assertNotIn("wrong", str(val))
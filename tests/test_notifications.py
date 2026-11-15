"""
Tests for in-app notifications.
"""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from classrooms.models import Classroom, ClassMembership
from quizzes.models import Quiz, Question, Choice, Assignment
from notifications.models import Notification
from notifications.services import notify, notify_many


class NotificationModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="nuser", password="x", role=User.Role.STUDENT,
        )

    def test_create_and_mark_read(self):
        n = Notification.objects.create(
            recipient=self.user, verb="Test notification",
        )
        self.assertFalse(n.is_read)
        self.assertIsNone(n.read_at)
        n.mark_read()
        self.assertTrue(n.is_read)
        self.assertIsNotNone(n.read_at)

    def test_service_never_raises(self):
        # notify() should not raise, even with bad args
        result = notify(None, "test")  # None recipient
        self.assertIsNone(result)


class NotificationViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="nview", password="x", role=User.Role.STUDENT,
        )

    def test_unread_count(self):
        self.client.force_login(self.user)
        Notification.objects.create(recipient=self.user, verb="A")
        Notification.objects.create(recipient=self.user, verb="B")
        r = self.client.get(reverse("notifications:unread_count"))
        self.assertEqual(r.json()["count"], 2)

    def test_unread_count_only_own(self):
        other = User.objects.create_user(
            username="nother", password="x", role=User.Role.STUDENT,
        )
        Notification.objects.create(recipient=other, verb="Not mine")
        self.client.force_login(self.user)
        r = self.client.get(reverse("notifications:unread_count"))
        self.assertEqual(r.json()["count"], 0)

    def test_mark_read(self):
        self.client.force_login(self.user)
        n = Notification.objects.create(recipient=self.user, verb="Test")
        r = self.client.post(reverse("notifications:mark_read", args=[n.pk]))
        self.assertEqual(r.status_code, 200)
        n.refresh_from_db()
        self.assertTrue(n.is_read)

    def test_cannot_mark_other_users_notification(self):
        other = User.objects.create_user(
            username="nx", password="x", role=User.Role.STUDENT,
        )
        n = Notification.objects.create(recipient=other, verb="Theirs")
        self.client.force_login(self.user)
        r = self.client.post(reverse("notifications:mark_read", args=[n.pk]))
        self.assertEqual(r.status_code, 404)


class NotificationSignalTests(TestCase):
    def setUp(self):
        Notification.objects.all().delete()

        self.teacher = User.objects.create_user(
            username="n_teacher", password="x", role=User.Role.TEACHER,
        )
        self.student = User.objects.create_user(
            username="n_student", password="x",
            role=User.Role.STUDENT, reg_number="REG_N",
        )
        self.classroom = Classroom.objects.create(
            name="Notif Class", teacher=self.teacher,
        )
        ClassMembership.objects.create(classroom=self.classroom, student=self.student)

        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Notif Quiz",
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
        )
        Assignment.objects.create(quiz=self.quiz, classroom=self.classroom)

    def test_publish_notifies_class_students(self):
        # Change status to published → should fire
        self.quiz.status = Quiz.Status.PUBLISHED
        self.quiz.save()

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.student, target_type="quizzes.Quiz",
                target_id=str(self.quiz.pk),
            ).exists()
        )
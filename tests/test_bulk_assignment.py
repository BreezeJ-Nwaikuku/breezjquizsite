"""
Tests for the bulk assignment flow.
"""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from classrooms.models import Classroom, ClassMembership
from quizzes.models import Quiz, Assignment


class BulkAssignmentTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="t_ba", password="x", role=User.Role.TEACHER,
        )
        self.other_teacher = User.objects.create_user(
            username="t_ba_other", password="x", role=User.Role.TEACHER,
        )
        self.student1 = User.objects.create_user(
            username="s1_ba", password="x", role=User.Role.STUDENT, reg_number="REG_BA1",
        )
        self.student2 = User.objects.create_user(
            username="s2_ba", password="x", role=User.Role.STUDENT, reg_number="REG_BA2",
        )

        self.classroom1 = Classroom.objects.create(name="Class Alpha", teacher=self.teacher)
        self.classroom2 = Classroom.objects.create(name="Class Beta", teacher=self.teacher)
        ClassMembership.objects.create(classroom=self.classroom1, student=self.student1)
        ClassMembership.objects.create(classroom=self.classroom1, student=self.student2)

        now = timezone.now()
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="Bulk Assign Quiz",
            status=Quiz.Status.PUBLISHED,
            availability_start=now - timedelta(hours=1),
            availability_end=now + timedelta(hours=1),
        )
        self.url = reverse("quizzes:assign", args=[self.quiz.pk])

    def test_assign_multiple_classrooms(self):
        self.client.force_login(self.teacher)
        r = self.client.post(self.url, {
            "classrooms": [self.classroom1.pk, self.classroom2.pk],
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.quiz.assignments.count(), 2)

    def test_assign_mixed_classrooms_and_students(self):
        self.client.force_login(self.teacher)
        r = self.client.post(self.url, {
            "classrooms": [self.classroom1.pk],
            "students": [self.student1.pk, self.student2.pk],
        })
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.quiz.assignments.count(), 3)

    def test_assign_empty_fails(self):
        self.client.force_login(self.teacher)
        r = self.client.post(self.url, {})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "at least one")
        self.assertEqual(self.quiz.assignments.count(), 0)

    def test_assign_idempotent(self):
        """Assigning the same class twice doesn't create a duplicate."""
        self.client.force_login(self.teacher)
        self.client.post(self.url, {"classrooms": [self.classroom1.pk]})
        self.client.post(self.url, {"classrooms": [self.classroom1.pk]})
        self.assertEqual(self.quiz.assignments.count(), 1)

    def test_unassign(self):
        self.client.force_login(self.teacher)
        assignment = Assignment.objects.create(quiz=self.quiz, classroom=self.classroom1)
        r = self.client.post(
            reverse("quizzes:unassign", args=[self.quiz.pk, assignment.pk])
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.quiz.assignments.count(), 0)

    def test_non_owner_cannot_assign(self):
        self.client.force_login(self.other_teacher)
        r = self.client.post(self.url, {"classrooms": [self.classroom1.pk]})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.quiz.assignments.count(), 0)

    def test_non_owner_cannot_unassign(self):
        assignment = Assignment.objects.create(quiz=self.quiz, classroom=self.classroom1)
        self.client.force_login(self.other_teacher)
        r = self.client.post(
            reverse("quizzes:unassign", args=[self.quiz.pk, assignment.pk])
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.quiz.assignments.count(), 1)
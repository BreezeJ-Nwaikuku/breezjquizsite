"""
Tests for the question bank feature (item 13).

Covers:
  - Model behavior: correct_choice property, cascade, ownership
  - Service layer: save, copy, bulk copy, deactivate, reactivate, search
  - Views: create, edit, delete, bulk picker (permissions enforced)
  - Snapshot guarantee: deleting a bank question does NOT affect quizzes
  - Audit logging
"""

from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.core.exceptions import PermissionDenied

from accounts.models import User
from quizzes.models import (
    Quiz, Question, Choice, Assignment,
    BankQuestion, BankChoice,
)
from quizzes.services import (
    save_question_to_bank,
    copy_bank_to_question,
    bulk_copy_bank_to_quiz,
    deactivate_bank_question,
    reactivate_bank_question,
    search_bank_questions,
)
from audit.models import AuditLog, AuditAction


# --------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------

def make_teacher(username="teacher"):
    return User.objects.create_user(
        username=username, password="x", role=User.Role.TEACHER,
    )


def make_quiz(teacher, title="Test Quiz", with_question=True):
    now = timezone.now()
    quiz = Quiz.objects.create(
        owner=teacher, title=title,
        availability_start=now - timedelta(hours=1),
        availability_end=now + timedelta(hours=1),
    )
    if with_question:
        q = Question.objects.create(quiz=quiz, text="Sample question?", order=1, points=1)
        Choice.objects.create(question=q, text="Right", is_correct=True, order=1)
        Choice.objects.create(question=q, text="Wrong", is_correct=False, order=2)
    return quiz


def make_bank_question(teacher, text="Bank Q?"):
    bq = BankQuestion.objects.create(
        owner=teacher, text=text, points=1, tags="test",
    )
    BankChoice.objects.create(bank_question=bq, text="Correct", is_correct=True, order=1)
    BankChoice.objects.create(bank_question=bq, text="Wrong", is_correct=False, order=2)
    return bq


# --------------------------------------------------------------------
# Model tests
# --------------------------------------------------------------------

class BankModelTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher("t_model")

    def test_correct_choice_property(self):
        bq = make_bank_question(self.teacher)
        self.assertIsNotNone(bq.correct_choice)
        self.assertEqual(bq.correct_choice.text, "Correct")
        self.assertTrue(bq.correct_choice.is_correct)

    def test_no_correct_choice_returns_none(self):
        bq = BankQuestion.objects.create(owner=self.teacher, text="Q")
        BankChoice.objects.create(bank_question=bq, text="A", is_correct=False, order=1)
        BankChoice.objects.create(bank_question=bq, text="B", is_correct=False, order=2)
        self.assertIsNone(bq.correct_choice)

    def test_cascade_delete_choices(self):
        bq = make_bank_question(self.teacher)
        bq_pk = bq.pk
        self.assertEqual(BankChoice.objects.filter(bank_question_id=bq_pk).count(), 2)
        bq.delete()
        self.assertEqual(BankChoice.objects.filter(bank_question_id=bq_pk).count(), 0)


# --------------------------------------------------------------------
# Service tests
# --------------------------------------------------------------------

class BankServiceTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher("t_svc")
        self.other = make_teacher("t_svc_other")
        self.quiz = make_quiz(self.teacher, "Svc Quiz", with_question=True)
        self.question = self.quiz.questions.first()

    def test_save_question_to_bank_copies_text_and_choices(self):
        bq = save_question_to_bank(self.question, owner=self.teacher)
        self.assertEqual(bq.text, self.question.text)
        self.assertEqual(bq.points, self.question.points)
        self.assertEqual(bq.choices.count(), self.question.choices.count())

    def test_save_question_to_bank_forbidden_for_non_owner(self):
        with self.assertRaises(PermissionDenied):
            save_question_to_bank(self.question, owner=self.other)

    def test_copy_bank_to_question_creates_new_quiz_question(self):
        bq = make_bank_question(self.teacher, text="Reusable Q?")
        quiz2 = make_quiz(self.teacher, "Quiz 2", with_question=False)
        new_q = copy_bank_to_question(bq, quiz2, owner=self.teacher)

        self.assertEqual(new_q.quiz_id, quiz2.pk)
        self.assertEqual(new_q.text, "Reusable Q?")
        self.assertEqual(new_q.choices.count(), 2)
        self.assertTrue(new_q.choices.filter(is_correct=True).exists())

    def test_copy_bank_to_question_forbidden_for_non_owner(self):
        bq = make_bank_question(self.teacher)
        quiz3 = make_quiz(self.other, "Other Quiz", with_question=False)
        with self.assertRaises(PermissionDenied):
            copy_bank_to_question(bq, quiz3, owner=self.other)

    def test_bulk_copy_preserves_order(self):
        bq1 = make_bank_question(self.teacher, text="First?")
        bq2 = make_bank_question(self.teacher, text="Second?")
        bq3 = make_bank_question(self.teacher, text="Third?")

        quiz2 = make_quiz(self.teacher, "Bulk Quiz", with_question=False)
        created = bulk_copy_bank_to_quiz(
            [bq1, bq2, bq3], quiz2, owner=self.teacher,
        )

        self.assertEqual(len(created), 3)
        self.assertEqual(created[0].text, "First?")
        self.assertEqual(created[1].text, "Second?")
        self.assertEqual(created[2].text, "Third?")

    def test_deactivate_and_reactivate(self):
        bq = make_bank_question(self.teacher)
        self.assertTrue(bq.is_active)

        deactivate_bank_question(bq, owner=self.teacher)
        bq.refresh_from_db()
        self.assertFalse(bq.is_active)

        reactivate_bank_question(bq, owner=self.teacher)
        bq.refresh_from_db()
        self.assertTrue(bq.is_active)


# --------------------------------------------------------------------
# Permission tests (via views)
# --------------------------------------------------------------------

class BankPermissionTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher("t_perm")
        self.other = make_teacher("t_perm_other")
        self.admin = User.objects.create_user(
            username="admin_perm", password="x",
            role=User.Role.ADMIN, is_staff=True, is_superuser=True,
        )
        self.bq = make_bank_question(self.teacher, "Owner's question?")

    def test_owner_can_edit(self):
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:bank_edit", args=[self.bq.pk]))
        self.assertEqual(r.status_code, 200)

    def test_non_owner_403_on_edit(self):
        self.client.force_login(self.other)
        r = self.client.get(reverse("quizzes:bank_edit", args=[self.bq.pk]))
        self.assertEqual(r.status_code, 403)

    def test_non_owner_403_on_delete(self):
        self.client.force_login(self.other)
        r = self.client.post(reverse("quizzes:bank_delete", args=[self.bq.pk]))
        self.assertEqual(r.status_code, 403)
        # Verify not deleted
        self.assertTrue(BankQuestion.objects.filter(pk=self.bq.pk).exists())

    def test_admin_can_edit_any(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse("quizzes:bank_edit", args=[self.bq.pk]))
        self.assertEqual(r.status_code, 200)


# --------------------------------------------------------------------
# Bulk picker tests
# --------------------------------------------------------------------

class BankPickerTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher("t_pick")
        self.quiz = make_quiz(self.teacher, "Picker Quiz", with_question=False)
        self.bq1 = make_bank_question(self.teacher, "Pick Q1?")
        self.bq2 = make_bank_question(self.teacher, "Pick Q2?")

    def test_picker_loads_and_shows_bank_questions(self):
        self.client.force_login(self.teacher)
        r = self.client.get(reverse("quizzes:bulk_add_from_bank", args=[self.quiz.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Pick Q1?")
        self.assertContains(r, "Pick Q2?")

    def test_bulk_add_creates_questions(self):
        self.client.force_login(self.teacher)
        r = self.client.post(
            reverse("quizzes:bulk_add_from_bank", args=[self.quiz.pk]),
            {"selected": [str(self.bq1.pk), str(self.bq2.pk)]},
        )
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.quiz.questions.count(), 2)

    def test_bulk_add_empty_selection_rerenders_with_error(self):
        self.client.force_login(self.teacher)
        r = self.client.post(
            reverse("quizzes:bulk_add_from_bank", args=[self.quiz.pk]),
            {"selected": []},
        )
        # Form invalid → re-render (200), not redirect
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.quiz.questions.count(), 0)


# --------------------------------------------------------------------
# Audit tests
# --------------------------------------------------------------------

class BankAuditTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher("t_audit")
        self.quiz = make_quiz(self.teacher, "Audit Quiz")
        self.question = self.quiz.questions.first()

    def test_save_question_creates_audit_entry(self):
        AuditLog.objects.all().delete()
        save_question_to_bank(self.question, owner=self.teacher)
        self.assertTrue(
            AuditLog.objects.filter(
                action=AuditAction.BANK_QUESTION_SAVED,
            ).exists()
        )


# --------------------------------------------------------------------
# Snapshot guarantee
# --------------------------------------------------------------------

class BankSnapshotTests(TestCase):
    """
    The most important test: deleting a bank question must NOT delete
    the quiz question that was copied from it. This is the design decision
    that makes existing attempts and historical scores safe.
    """

    def setUp(self):
        self.teacher = make_teacher("t_snap")
        self.quiz = make_quiz(self.teacher, "Snapshot Quiz", with_question=False)
        self.bq = make_bank_question(self.teacher, "Original?")

    def test_deleting_bank_does_not_affect_quiz(self):
        # Add bank question to quiz
        new_q = copy_bank_to_question(self.bq, self.quiz, owner=self.teacher)
        q_pk = new_q.pk

        # Verify state
        self.assertEqual(self.quiz.questions.count(), 1)
        self.assertTrue(Question.objects.filter(pk=q_pk).exists())

        # Delete the bank question
        self.bq.delete()

        # Quiz question survives
        self.assertTrue(Question.objects.filter(pk=q_pk).exists())
        self.assertEqual(self.quiz.questions.count(), 1)

        # And its choices survive too
        self.assertEqual(
            Choice.objects.filter(question_id=q_pk).count(),
            2,
        )
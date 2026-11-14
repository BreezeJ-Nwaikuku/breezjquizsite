from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from .models import Quiz, Question, Choice, Assignment


def make_quiz(owner, *, status=Quiz.Status.PUBLISHED, started=True,
              offset_start=-1, offset_end=1, n_questions=2, per_points=1):
    now = timezone.now()
    quiz = Quiz.objects.create(
        owner=owner,
        title="Test Quiz",
        status=status,
        availability_start=now + timedelta(hours=offset_start),
        availability_end=now + timedelta(hours=offset_end),
        question_time_seconds=30,
        attempt_limit=1,
        passing_score_percent=50,
        quiz_started_at=now if started else None,
    )
    for i in range(n_questions):
        q = Question.objects.create(quiz=quiz, text=f"Q{i+1}", order=i, points=per_points)
        Choice.objects.create(question=q, text="right", is_correct=True, order=0)
        Choice.objects.create(question=q, text="wrong", is_correct=False, order=1)
    return quiz


class PublishValidationTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user("t1", password="x", role=User.Role.TEACHER)

    def test_no_questions_fails(self):
        now = timezone.now()
        q = Quiz.objects.create(
            owner=self.teacher, title="Empty",
            availability_start=now, availability_end=now + timedelta(hours=1),
        )
        errs = q.publish_validation_errors()
        self.assertTrue(any("at least one question" in e for e in errs))

    def test_question_without_correct_fails(self):
        now = timezone.now()
        q = Quiz.objects.create(
            owner=self.teacher, title="NoCorrect",
            availability_start=now, availability_end=now + timedelta(hours=1),
        )
        qq = Question.objects.create(quiz=q, text="?", order=0)
        Choice.objects.create(question=qq, text="a", is_correct=False)
        Choice.objects.create(question=qq, text="b", is_correct=False)
        errs = q.publish_validation_errors()
        self.assertTrue(any("exactly one correct" in e for e in errs))

    def test_question_with_two_correct_fails(self):
        now = timezone.now()
        q = Quiz.objects.create(
            owner=self.teacher, title="TwoCorrect",
            availability_start=now, availability_end=now + timedelta(hours=1),
        )
        qq = Question.objects.create(quiz=q, text="?", order=0)
        Choice.objects.create(question=qq, text="a", is_correct=True)
        Choice.objects.create(question=qq, text="b", is_correct=True)
        errs = q.publish_validation_errors()
        self.assertTrue(any("exactly one correct" in e for e in errs))

    def test_valid_quiz_has_no_errors(self):
        q = make_quiz(self.teacher)
        self.assertEqual(q.publish_validation_errors(), [])


class StartGateTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user("t2", password="x", role=User.Role.TEACHER)
        self.student = User.objects.create_user(
            "s2", password="x", role=User.Role.STUDENT, reg_number="REG-2",
        )

    def _assign(self, quiz):
        Assignment.objects.create(quiz=quiz, student=self.student)

    def test_student_cannot_take_before_started(self):
        quiz = make_quiz(self.teacher, started=False)
        self._assign(quiz)
        self.client.force_login(self.student)
        r = self.client.get(f"/attempts/take/{quiz.id}/")
        self.assertIn(r.status_code, (301, 302))
        self.assertIn(f"/attempts/waiting/{quiz.id}/", r["Location"])

    def test_student_can_take_after_started(self):
        quiz = make_quiz(self.teacher, started=True)
        self._assign(quiz)
        self.client.force_login(self.student)
        r = self.client.get(f"/attempts/take/{quiz.id}/")
        self.assertEqual(r.status_code, 200)
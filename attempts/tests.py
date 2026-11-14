from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User
from classrooms.models import Classroom, ClassMembership
from quizzes.models import Quiz, Question, Choice, Assignment, WaitingRoomEntry
from .models import Attempt, Answer
from .services import build_attempt, submit_answer, finalize_attempt, quizzes_visible_to_student


def make_student(reg, username=None):
    return User.objects.create_user(
        username or reg, password="x", role=User.Role.STUDENT, reg_number=reg,
    )


def make_teacher():
    return User.objects.create_user("teach", password="x", role=User.Role.TEACHER)


def make_quiz(teacher, *, started=True, limit=1, seconds=30, points=2):
    now = timezone.now()
    quiz = Quiz.objects.create(
        owner=teacher, title="Q",
        status=Quiz.Status.PUBLISHED,
        availability_start=now - timedelta(hours=1),
        availability_end=now + timedelta(hours=1),
        question_time_seconds=seconds,
        attempt_limit=limit,
        passing_score_percent=50,
        quiz_started_at=now if started else None,
    )
    q1 = Question.objects.create(quiz=quiz, text="1", order=1, points=points)
    c1 = Choice.objects.create(question=q1, text="right", is_correct=True)
    Choice.objects.create(question=q1, text="wrong", is_correct=False)
    q2 = Question.objects.create(quiz=quiz, text="2", order=2, points=points)
    Choice.objects.create(question=q2, text="wrong", is_correct=False)
    Choice.objects.create(question=q2, text="right", is_correct=True)
    return quiz, q1, c1


class StartGateServiceTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.student = make_student("REG-100")

    def test_build_attempt_refuses_when_not_started(self):
        quiz, _, _ = make_quiz(self.teacher, started=False)
        Assignment.objects.create(quiz=quiz, student=self.student)
        with self.assertRaises(PermissionError):
            build_attempt(self.student, quiz)

    def test_build_attempt_succeeds_after_start(self):
        quiz, _, _ = make_quiz(self.teacher, started=True)
        Assignment.objects.create(quiz=quiz, student=self.student)
        a = build_attempt(self.student, quiz)
        self.assertEqual(a.status, Attempt.Status.IN_PROGRESS)


class TimingTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.student = make_student("REG-101")
        self.quiz, self.q1, self.c1 = make_quiz(self.teacher, seconds=30, points=2)
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def test_first_question_timer_starts_lazily(self):
        """B2: build_attempt does NOT start any timer."""
        a = build_attempt(self.student, self.quiz)
        first = a.questions.order_by("position").first()
        self.assertIsNone(first.started_at)
        self.assertIsNone(first.deadline)

    def test_late_submission_recorded_as_unanswered(self):
        a = build_attempt(self.student, self.quiz)
        first = a.questions.order_by("position").first()
        # simulate time having already expired
        first.started_at = timezone.now() - timedelta(minutes=5)
        first.deadline = timezone.now() - timedelta(minutes=4)
        first.save()
        submit_answer(self.student, a.id, first.id, self.c1.id)
        ans = Answer.objects.get(attempt_question=first)
        self.assertIsNone(ans.choice)


class ScoringTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.student = make_student("REG-102")
        self.quiz, self.q1, self.c1 = make_quiz(self.teacher, points=2)
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def test_score_computed_from_stored_answers(self):
        a = build_attempt(self.student, self.quiz)
        first = a.questions.order_by("position").first()
        submit_answer(self.student, a.id, first.id, self.c1.id)
        second = a.questions.order_by("position")[1]
        submit_answer(self.student, a.id, second.id, None)
        finalize_attempt(a)
        a.refresh_from_db()
        self.assertEqual(a.status, Attempt.Status.COMPLETED)
        self.assertEqual(a.score, 2)
        self.assertEqual(a.max_score, 4)
        self.assertTrue(hasattr(a, "snapshot"))

    def test_duplicate_finalization_is_idempotent(self):
        a = build_attempt(self.student, self.quiz)
        finalize_attempt(a)
        finalize_attempt(a)
        a.refresh_from_db()
        self.assertEqual(a.status, Attempt.Status.COMPLETED)


class AttemptLimitTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.student = make_student("REG-103")
        self.quiz, _, _ = make_quiz(self.teacher, limit=1)
        Assignment.objects.create(quiz=self.quiz, student=self.student)

    def test_limit_enforced(self):
        a = build_attempt(self.student, self.quiz)
        finalize_attempt(a)
        with self.assertRaises(PermissionError):
            build_attempt(self.student, self.quiz)


class ObjectAuthTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.alice = make_student("REG-A", "alice")
        self.bob = make_student("REG-B", "bob")
        self.quiz, _, _ = make_quiz(self.teacher)
        Assignment.objects.create(quiz=self.quiz, student=self.alice)

    def test_bob_cannot_access_alice_attempt(self):
        alice_attempt = build_attempt(self.alice, self.quiz)
        self.client.force_login(self.bob)
        r = self.client.get(f"/reports/results/{alice_attempt.id}/")
        self.assertEqual(r.status_code, 404)


class VisibilityTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.student = make_student("REG-200")
        self.classroom = Classroom.objects.create(name="C1", teacher=self.teacher)
        ClassMembership.objects.create(classroom=self.classroom, student=self.student)

    def test_quiz_visible_via_classroom_assignment(self):
        quiz, _, _ = make_quiz(self.teacher)
        Assignment.objects.create(quiz=quiz, classroom=self.classroom)
        visible = list(quizzes_visible_to_student(self.student))
        self.assertIn(quiz, visible)

    def test_unassigned_quiz_not_visible(self):
        quiz, _, _ = make_quiz(self.teacher)
        visible = list(quizzes_visible_to_student(self.student))
        self.assertNotIn(quiz, visible)


class WaitingRoomTests(TestCase):
    def setUp(self):
        self.teacher = make_teacher()
        self.alice = make_student("REG-W1", "alice")
        self.bob = make_student("REG-W2", "bob")
        self.quiz, _, _ = make_quiz(self.teacher, started=False)
        Assignment.objects.create(quiz=self.quiz, student=self.alice)
        Assignment.objects.create(quiz=self.quiz, student=self.bob)

    def test_waiting_room_page_creates_entry(self):
        self.client.force_login(self.alice)
        r = self.client.get(f"/attempts/waiting/{self.quiz.id}/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(
            WaitingRoomEntry.objects.filter(
                quiz=self.quiz, student=self.alice, left_at__isnull=True,
            ).exists()
        )

    def test_status_json_lists_reg_numbers(self):
        self.client.force_login(self.alice)
        self.client.get(f"/attempts/waiting/{self.quiz.id}/")
        self.client.force_login(self.bob)
        self.client.get(f"/attempts/waiting/{self.quiz.id}/")

        self.client.force_login(self.alice)
        r = self.client.get(f"/attempts/waiting/{self.quiz.id}/status.json")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertFalse(data["started"])
        self.assertIn("REG-W1", data["reg_numbers"])
        self.assertIn("REG-W2", data["reg_numbers"])
        self.assertEqual(data["count"], 2)

    def test_status_json_reports_started_after_admin_start(self):
        self.client.force_login(self.alice)
        self.client.get(f"/attempts/waiting/{self.quiz.id}/")

        # Admin (teacher) hits start endpoint
        self.client.force_login(self.teacher)
        r = self.client.post(f"/quizzes/{self.quiz.id}/start/")
        self.assertIn(r.status_code, (301, 302))
        self.quiz.refresh_from_db()
        self.assertIsNotNone(self.quiz.quiz_started_at)

        self.client.force_login(self.alice)
        data = self.client.get(f"/attempts/waiting/{self.quiz.id}/status.json").json()
        self.assertTrue(data["started"])
        self.assertIn("take_url", data)
        self.assertIn(f"/attempts/take/{self.quiz.id}/", data["take_url"])

    def test_waiting_room_requires_login(self):
        r = self.client.get(f"/attempts/waiting/{self.quiz.id}/")
        self.assertIn(r.status_code, (301, 302))
        self.assertIn("/accounts/login/", r["Location"])

    def test_non_assigned_student_still_redirected_on_take(self):
        outsider = make_student("REG-OUT", "out")
        self.client.force_login(outsider)
        r = self.client.get(f"/attempts/take/{self.quiz.id}/", follow=False)
        # Not started → waiting room
        self.assertIn(r.status_code, (301, 302))
        self.assertIn(f"/attempts/waiting/{self.quiz.id}/", r["Location"])
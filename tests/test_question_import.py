from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from quizzes.models import Quiz, Question, Choice
from quizzes.import_questions import parse_csv, create_questions


HEADER = "question,choice_1,choice_2,choice_3,choice_4,correct_index,points,explanation\n"


class ParserTests(TestCase):
    def test_valid_row(self):
        data = HEADER + "What is SQL?,Structured Query Language,Simple Question Language,,,1,1,Standard query language\n"
        rows = parse_csv(data.encode("utf-8"))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].status, "ok")
        self.assertEqual(rows[0].question, "What is SQL?")
        self.assertEqual(rows[0].choices, ["Structured Query Language", "Simple Question Language"])
        self.assertEqual(rows[0].correct_index, 1)
        self.assertEqual(rows[0].points, 1)

    def test_invalid_correct_index(self):
        data = HEADER + "Q?,A,B,,,3,1,\n"   # index 3 but only 2 choices
        rows = parse_csv(data.encode("utf-8"))
        self.assertEqual(rows[0].status, "invalid")
        self.assertIn("correct_index", rows[0].reason)

    def test_missing_question(self):
        data = HEADER + ",A,B,,,1,1,\n"
        rows = parse_csv(data.encode("utf-8"))
        self.assertEqual(rows[0].status, "invalid")

    def test_too_few_choices(self):
        data = HEADER + "Q?,OnlyOne,,,,1,,\n"   # only 1 choice (choice_2..4 blank)
        rows = parse_csv(data.encode("utf-8"))
        self.assertEqual(rows[0].status, "invalid")
        self.assertIn("at least 2", rows[0].reason)

    def test_missing_columns(self):
        data = "question,choice_1\nQ?,A\n"
        with self.assertRaises(ValueError):
            parse_csv(data.encode("utf-8"))

    def test_utf8_bom_handled(self):
        # Excel saves CSV with BOM
        data = "\ufeff" + HEADER + "Q?,A,B,,,1,1,\n"
        rows = parse_csv(data.encode("utf-8"))
        self.assertEqual(rows[0].status, "ok")


class CreateQuestionsTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher_x", password="x", role=User.Role.TEACHER,
        )
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="SQL Test",
            availability_start="2026-01-01T00:00:00Z",
            availability_end="2026-12-31T23:59:59Z",
        )

    def test_creates_questions_and_choices(self):
        data = HEADER + (
            "What is SQL?,Structured Query Language,Simple Question Language,,,1,1,\n"
            "Which clause filters rows?,WHERE,GROUP BY,ORDER BY,HAVING,1,1,WHERE filters before aggregation\n"
        )
        rows = parse_csv(data.encode("utf-8"))
        created = create_questions(self.quiz, rows)

        self.assertEqual(created, 2)
        self.assertEqual(self.quiz.questions.count(), 2)

        q1 = self.quiz.questions.order_by("order").first()
        self.assertEqual(q1.text, "What is SQL?")
        self.assertEqual(q1.choices.count(), 2)
        self.assertTrue(q1.choices.get(order=1).is_correct)
        self.assertFalse(q1.choices.get(order=2).is_correct)

        q2 = self.quiz.questions.order_by("order").last()
        self.assertEqual(q2.choices.count(), 4)
        self.assertTrue(q2.choices.get(order=1).is_correct)

    def test_ignores_invalid_rows(self):
        data = HEADER + (
            "Valid?,A,B,,,1,1,\n"          # ok
            "Invalid?,A,B,,,3,1,\n"        # bad index
            ",A,B,,,1,1,\n"                 # missing text
        )
        rows = parse_csv(data.encode("utf-8"))
        created = create_questions(self.quiz, rows)
        self.assertEqual(created, 1)
        self.assertEqual(self.quiz.questions.count(), 1)

    def test_rollback_on_partial_failure(self):
        """If any row raises, nothing gets committed."""
        # Force a failure by passing a bad points value that slipped past the parser
        from quizzes.import_questions import ParsedRow
        rows = [
            ParsedRow(line=2, question="Q1", choices=["A", "B"],
                      correct_index=1, points=1, status="ok"),
            ParsedRow(line=3, question="Q2", choices=["A", "B"],
                      correct_index=1, points=-999, status="ok"),  # will fail at DB
        ]
        try:
            create_questions(self.quiz, rows)
        except Exception:
            pass
        # Because points=-999 is unsigned in DB, this raises IntegrityError;
        # the transaction rolls back, so no questions exist.
        self.assertEqual(self.quiz.questions.count(), 0)


class ImportViewTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            "teacher_v", password="x", role=User.Role.TEACHER,
        )
        self.other = User.objects.create_user(
            "other", password="x", role=User.Role.TEACHER,
        )
        self.quiz = Quiz.objects.create(
            owner=self.teacher, title="View Test",
            availability_start="2026-01-01T00:00:00Z",
            availability_end="2026-12-31T23:59:59Z",
        )

    def _upload(self, csv_text, dry_run=True, user=None):
        self.client.force_login(user or self.teacher)
        f = SimpleUploadedFile(
            "questions.csv", csv_text.encode("utf-8"), content_type="text/csv",
        )
        data = {"csv_file": f}
        if dry_run:
            data["dry_run"] = "on"
        return self.client.post(
            reverse("quizzes:import_questions", args=[self.quiz.pk]), data,
        )

    def test_preview_does_not_create(self):
        csv_text = HEADER + "Q?,A,B,,,1,1,\n"
        r = self._upload(csv_text, dry_run=True)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.quiz.questions.count(), 0)

    def test_import_creates(self):
        csv_text = HEADER + "Q?,A,B,,,1,1,\n"
        r = self._upload(csv_text, dry_run=False)
        self.assertEqual(r.status_code, 302)  # redirected to quiz edit
        self.assertEqual(self.quiz.questions.count(), 1)

    def test_other_teacher_forbidden(self):
        csv_text = HEADER + "Q?,A,B,,,1,1,\n"
        r = self._upload(csv_text, dry_run=True, user=self.other)
        self.assertEqual(r.status_code, 403)
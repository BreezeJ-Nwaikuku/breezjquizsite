from django.test import TestCase

from .models import User, StudentAccessToken


class RegNumberLoginTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            "s1", password="x", role=User.Role.STUDENT, reg_number="REG/2024/001",
        )

    def test_login_by_reg_number(self):
        r = self.client.post("/accounts/login/student/",
                             {"reg_number": "REG/2024/001"})
        self.assertIn(r.status_code, (301, 302))
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_login_case_insensitive(self):
        r = self.client.post("/accounts/login/student/",
                             {"reg_number": "reg/2024/001"})
        self.assertIn(r.status_code, (301, 302))

    def test_wrong_reg_number_rejected(self):
        r = self.client.post("/accounts/login/student/",
                             {"reg_number": "nope"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "No student")

    def test_inactive_student_rejected(self):
        self.student.is_active = False
        self.student.save()
        r = self.client.post("/accounts/login/student/",
                             {"reg_number": "REG/2024/001"})
        self.assertContains(r, "deactivated")


class TokenLoginTests(TestCase):
    def setUp(self):
        self.student = User.objects.create_user(
            "s2", password="x", role=User.Role.STUDENT, reg_number="REG/2024/002",
        )

    def test_valid_token_logs_in(self):
        t = StudentAccessToken.objects.create(student=self.student)
        r = self.client.get(f"/accounts/join/{t.id}/")
        self.assertIn(r.status_code, (301, 302))
        # Session now authenticated
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_revoked_token_404(self):
        t = StudentAccessToken.objects.create(student=self.student)
        t.revoked_at = t.created_at
        t.save()
        r = self.client.get(f"/accounts/join/{t.id}/")
        self.assertEqual(r.status_code, 404)

    def test_unknown_token_404(self):
        import uuid
        r = self.client.get(f"/accounts/join/{uuid.uuid4()}/")
        self.assertEqual(r.status_code, 404)
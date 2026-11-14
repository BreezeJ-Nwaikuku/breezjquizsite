"""
Tests for the bulk CSV student import.
"""

import io

from django.test import TestCase
from django.urls import reverse

from accounts.models import User


class BulkImportTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="admin_bulk", password="x",
            role=User.Role.ADMIN, is_staff=True, is_superuser=True,
        )
        self.teacher = User.objects.create_user(
            username="teacher_bulk", password="x", role=User.Role.TEACHER,
        )
        self.url = reverse("accounts:import_users_csv")

    def _csv_file(self, content):
        f = io.BytesIO(content.encode("utf-8"))
        f.name = "test.csv"
        return f

    def test_non_admin_403(self):
        self.client.force_login(self.teacher)
        r = self.client.get(self.url)
        # staff_member_required redirects non-staff to admin login
        self.assertIn(r.status_code, (302, 403))

    def test_preview_does_not_create(self):
        self.client.force_login(self.admin)
        csv = "reg_number,first_name,last_name\nREG_101,Alice,Okafor\nREG_102,Bob,Adamu\n"
        r = self.client.post(self.url, {
            "csv_file": self._csv_file(csv),
            "dry_run": "on",
        })
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Will create")
        self.assertEqual(User.objects.filter(reg_number__startswith="REG_1").count(), 0)

    def test_import_creates_users(self):
        self.client.force_login(self.admin)
        csv = "reg_number,first_name,last_name\nREG_201,Ade,Lagos\nREG_202,Chi,Enugu\n"
        r = self.client.post(self.url, {
            "csv_file": self._csv_file(csv),
            # dry_run omitted = import
        })
        self.assertEqual(r.status_code, 302)

        self.assertEqual(User.objects.filter(reg_number="REG_201").count(), 1)
        self.assertEqual(User.objects.filter(reg_number="REG_202").count(), 1)

        ade = User.objects.get(reg_number="REG_201")
        self.assertEqual(ade.first_name, "Ade")
        self.assertEqual(ade.role, User.Role.STUDENT)
        self.assertFalse(ade.has_usable_password())

    def test_duplicate_skipped(self):
        User.objects.create_user(
            username="existing", password="x", role=User.Role.STUDENT,
            reg_number="REG_301",
        )
        self.client.force_login(self.admin)
        csv = "reg_number,first_name,last_name\nREG_301,Dup,Person\nREG_302,New,Person\n"
        self.client.post(self.url, {"csv_file": self._csv_file(csv)})

        # Only one new user (REG_302) created
        self.assertEqual(User.objects.filter(reg_number="REG_302").count(), 1)
        # The duplicate wasn't modified
        self.assertEqual(User.objects.filter(reg_number="REG_301").count(), 1)

    def test_missing_column_rejected(self):
        self.client.force_login(self.admin)
        csv = "reg_number,first_name\nREG_401,OnlyFirst\n"
        r = self.client.post(self.url, {"csv_file": self._csv_file(csv)})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "missing required column")
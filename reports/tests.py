import os
from pathlib import Path
from django.test import TestCase
from django.conf import settings


class BackupScriptTests(TestCase):
    """Smoke-test that the operational scripts are present and sane."""

    def setUp(self):
        self.deploy_dir = Path(settings.BASE_DIR) / "deployment"
        self.backup = self.deploy_dir / "backup.ps1"
        self.restore = self.deploy_dir / "restore.ps1"

    def test_backup_script_exists(self):
        self.assertTrue(self.backup.exists(), "deployment/backup.ps1 is missing")

    def test_backup_script_invokes_pg_dump(self):
        content = self.backup.read_text(encoding="utf-8-sig")
        self.assertIn("pg_dump", content)
        self.assertIn("--format=custom", content)
        self.assertIn("DATABASE_NAME", content)
        self.assertIn("DATABASE_PASSWORD", content)

    def test_backup_script_clears_password(self):
        content = self.backup.read_text(encoding="utf-8-sig")
        self.assertIn("Remove-Item Env:PGPASSWORD", content)

    def test_restore_script_exists(self):
        self.assertTrue(self.restore.exists(), "deployment/restore.ps1 is missing")

    def test_restore_script_invokes_pg_restore(self):
        content = self.restore.read_text(encoding="utf-8-sig")
        self.assertIn("pg_restore", content)
        self.assertIn("--clean", content)
        self.assertIn("--if-exists", content)

    def test_restore_script_has_force_guard(self):
        content = self.restore.read_text(encoding="utf-8-sig")
        self.assertIn("RESTORE", content)
        self.assertIn("if (-not $Force)", content)
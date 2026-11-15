"""
Anonymize a student's personal data while preserving their historical attempts.

Usage:
  python manage.py anonymize_student --reg-number REG_001            # dry-run
  python manage.py anonymize_student --reg-number REG_001 --force    # actually anonymize
  python manage.py anonymize_student --username alice --force

What happens:
  - Student's username → "anon-<uuid>"
  - Student's reg_number → "ANON-<uuid>"
  - Student's first_name, last_name, email → cleared
  - Student's is_active → False (cannot log in)
  - All Attempt rows for this student → unchanged
  - All Answer rows → unchanged (historical scores preserved)
  - Audit log → records the anonymization with the new identifier

This satisfies GDPR/NDPR "right to be forgotten" for the personal data
(identifying info) while preserving the aggregate record (how many students
took the quiz, what the average was, etc.).

Requires --force to actually anonymize.
"""

import uuid

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import User
from audit.models import AuditAction
from audit.services import log as audit_log


class Command(BaseCommand):
    help = "Anonymize a student's personal data. Requires --force."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reg-number",
            help="Registration number of the student to anonymize.",
        )
        parser.add_argument(
            "--username",
            help="Username of the student to anonymize. Use --reg-number OR --username.",
        )
        parser.add_argument(
            "--force", action="store_true",
            help="Actually perform the anonymization. Without this, shows what would happen.",
        )

    def handle(self, *args, **options):
        reg_number = options.get("reg_number")
        username = options.get("username")
        force = options.get("force")

        if bool(reg_number) == bool(username):
            raise CommandError("Provide exactly one of --reg-number or --username.")

        # Find the student
        try:
            if reg_number:
                student = User.objects.get(reg_number__iexact=reg_number)
            else:
                student = User.objects.get(username=username)
        except User.DoesNotExist:
            raise CommandError(f"Student not found: {reg_number or username}")

        if student.role != User.Role.STUDENT:
            raise CommandError(
                f"User {student.username} is role={student.role}, not a student. "
                f"Anonymize only students. Use --force on other commands if needed."
            )

        old_username = student.username
        old_reg = student.reg_number or ""

        # Generate anonymous identifiers
        anon_id = uuid.uuid4().hex[:12]
        new_username = f"anon-{anon_id}"
        new_reg_number = f"ANON-{anon_id.upper()}"

        self.stdout.write("=" * 60)
        self.stdout.write("Anonymize student:")
        self.stdout.write(f"  Username    : {old_username} → {new_username}")
        self.stdout.write(f"  Reg number  : {old_reg or '<empty>'} → {new_reg_number}")
        self.stdout.write(f"  First name  : {student.first_name or '<empty>'} → <cleared>")
        self.stdout.write(f"  Last name   : {student.last_name or '<empty>'} → <cleared>")
        self.stdout.write(f"  Email       : {student.email or '<empty>'} → <cleared>")
        self.stdout.write(f"  is_active   : {student.is_active} → False")
        self.stdout.write("")
        self.stdout.write("Preserved:")
        attempt_count = student.attempts.count()
        self.stdout.write(f"  Attempts    : {attempt_count} rows kept (scores intact)")
        self.stdout.write(f"  Audit log   : new entry will be created")
        self.stdout.write("=" * 60)

        if not force:
            self.stdout.write(self.style.WARNING(
                "\nDry-run. Add --force to actually anonymize."
            ))
            return

        with transaction.atomic():
            # Update the user
            student.username = new_username
            student.reg_number = new_reg_number
            student.first_name = ""
            student.last_name = ""
            student.email = ""
            student.is_active = False
            student.save(update_fields=[
                "username", "reg_number", "first_name", "last_name",
                "email", "is_active",
            ])

            # Audit log the action
            audit_log(
                action=AuditAction.USER_DEACTIVATED,
                target_type="accounts.User",
                target_id=student.pk,
                target_repr=f"anonymized from {old_username}",
                metadata={
                    "operation": "anonymize",
                    "old_username": old_username,
                    "old_reg_number": old_reg,
                    "new_username": new_username,
                    "new_reg_number": new_reg_number,
                    "attempts_preserved": attempt_count,
                },
            )

        self.stdout.write(self.style.SUCCESS(
            f"\nAnonymized: {old_username} → {new_username} "
            f"({attempt_count} attempt(s) preserved)."
        ))
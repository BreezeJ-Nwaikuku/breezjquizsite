"""
Clear all rate-limit counters.

Useful if the cache gets corrupted or a legitimate user is somehow stuck
at the limit (which shouldn't happen given the 60-second window, but
operations sometimes surprise us).

Usage:
  python manage.py reset_rate_limits
  python manage.py reset_rate_limits --user REG_001
"""

from django.core.cache import cache
from django.core.management.base import BaseCommand

from accounts.models import User


class Command(BaseCommand):
    help = "Clear rate-limit counters for waiting-room polling."

    def add_arguments(self, parser):
        parser.add_argument("--user", help="Only reset for this user (username or reg_number)")

    def handle(self, *args, **options):
        if options["user"]:
            ident = options["user"]
            try:
                user = User.objects.get(username=ident)
            except User.DoesNotExist:
                try:
                    user = User.objects.get(reg_number__iexact=ident)
                except User.DoesNotExist:
                    self.stdout.write(self.style.ERROR(f"User '{ident}' not found."))
                    return

            key = f"ratelimit:waiting_status:u:{user.pk}"
            cache.delete(key)
            self.stdout.write(self.style.SUCCESS(f"Rate limit cleared for {ident} ({key})"))
        else:
            # Clear all rate-limit keys
            deleted = 0
            try:
                # LocMemCache doesn't expose keys, so we have to clear all
                cache.clear()
                self.stdout.write(self.style.SUCCESS("All cache cleared."))
            except Exception as e:
                self.stdout.write(self.style.ERROR(f"Failed: {e}"))
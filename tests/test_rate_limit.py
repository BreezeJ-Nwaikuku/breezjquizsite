"""
Rate-limit tests for django-axes.

These tests use override_settings so they don't depend on the values in
config/settings.py — they always test against a known-good configuration.

Requires:
    - axes >= 7.0 in INSTALLED_APPS
    - axes.middleware.AxesMiddleware in MIDDLEWARE (last)
    - axes.backends.AxesStandaloneBackend in AUTHENTICATION_BACKENDS (first)
    - `python manage.py migrate axes` has been run
"""

from django.test import TestCase, override_settings
from django.urls import reverse

from axes.models import AccessAttempt
from accounts.models import User


@override_settings(
    AXES_ENABLED=True,
    AXES_FAILURE_LIMIT=5,
    AXES_COOLOFF_TIME=0.25,   # hours (15 min)
    AXES_LOCKOUT_TEMPLATE="accounts/lockout.html",
    AXES_HTTP_RESPONSE_CODE=429,
    AXES_RESET_ON_SUCCESS=True,
    AXES_LOCK_OUT_AT_FAILURE=True,
)
class RateLimitTests(TestCase):
    """Verify django-axes locks out after repeated wrong passwords."""

    def setUp(self):
        # Clean slate — a leftover lockout from another test would poison these
        AccessAttempt.objects.all().delete()

        self.user = User.objects.create_user(
            username="locktest",
            password="correct-horse-battery-staple-9",
            role=User.Role.TEACHER,
        )
        self.login_url = reverse("accounts:login")

    def tearDown(self):
        AccessAttempt.objects.all().delete()

    def _fail_login(self):
        """One wrong password attempt. Returns the response."""
        return self.client.post(self.login_url, {
            "username": "locktest",
            "password": "wrong-password",
        })

    def test_locks_after_five_failures(self):
        """
        5 wrong attempts → the 6th is blocked with 429 and no session.
        """
        for _ in range(5):
            self._fail_login()

        r = self._fail_login()

        self.assertEqual(
            r.status_code, 429,
            f"Expected 429 lockout after 5 failures; got {r.status_code}"
        )
        self.assertFalse(
            "_auth_user_id" in self.client.session,
            "Locked-out user should not be authenticated"
        )

    def test_correct_login_still_works_below_threshold(self):
        """
        4 wrong attempts, then the correct password → login succeeds.

        This proves the threshold is 5 (not lower) and that a legitimate
        user who mistyped a few times can still get in.
        """
        for _ in range(4):
            self._fail_login()

        r = self.client.post(self.login_url, {
            "username": "locktest",
            "password": "correct-horse-battery-staple-9",
        })

        self.assertEqual(
            r.status_code, 302,
            f"Correct login should redirect after 4 failures; got {r.status_code}"
        )
        self.assertIn("_auth_user_id", self.client.session)

        def test_locking_one_user_does_not_lock_another(self):
            """
            Locking 'locktest' does not lock 'otheruser'.

            Uses a fresh client for otheruser — Django's test client shares
            cookies across requests, so without a fresh client the second user
            inherits the first user's session.
            """
            from django.test import Client

            User.objects.create_user(
                username="otheruser",
                password="other-strong-pass-abc-123",
                role=User.Role.TEACHER,
            )

            # Lock 'locktest'
            for _ in range(5):
                self._fail_login()

            # Fresh client for otheruser — separate session, separate cookie
            other_client = Client()
            r = other_client.post(self.login_url, {
                "username": "otheruser",
                "password": "other-strong-pass-abc-123",
            })

            self.assertEqual(
                r.status_code, 302,
                f"Other user should log in fine; got {r.status_code}"
            )
            self.assertIn("_auth_user_id", other_client.session)
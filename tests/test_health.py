from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.db.utils import OperationalError


class HealthEndpointTests(TestCase):

    def setUp(self):
        self.url = reverse("reports:health")

    def test_health_returns_ok_when_db_is_up(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["db"], "ok")
        self.assertIn("db_response_ms", data)
        self.assertIsInstance(data["db_response_ms"], int)
        self.assertIn("uptime_seconds", data)
        self.assertIn("version", data)

    def test_health_returns_503_when_db_is_down(self):
        with patch("reports.views.connection.cursor") as mock_cursor:
            mock_cursor.side_effect = OperationalError("connection refused")
            response = self.client.get(self.url)
        self.assertEqual(response.status_code, 503)
        data = response.json()
        self.assertEqual(data["status"], "error")
        self.assertEqual(data["db"], "error")
        self.assertIn("error", data)

    def test_health_token_gate(self):
        with patch.dict("os.environ", {"HEALTH_TOKEN": "secret123"}):
            # No token → 403
            r = self.client.get(self.url)
            self.assertEqual(r.status_code, 403)

            # Wrong token → 403
            r = self.client.get(self.url, {"token": "wrong"})
            self.assertEqual(r.status_code, 403)

            # Correct token in query → 200
            r = self.client.get(self.url, {"token": "secret123"})
            self.assertEqual(r.status_code, 200)

            # Correct token in header → 200
            r = self.client.get(self.url, HTTP_AUTHORIZATION="Bearer secret123")
            self.assertEqual(r.status_code, 200)
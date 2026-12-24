import unittest
from app import app


class TestApplication(unittest.TestCase):

    def setUp(self):
        self.client = app.test_client()

    def test_home(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["message"],
            "Cloud Native Reliability Platform"
        )

    def test_health(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json()["status"], "healthy"
        )

    def test_metrics(self):
        self.client.get("/missing")
        response = self.client.get("/metrics")

        self.assertEqual(response.status_code, 200)
        self.assertTrue(
            response.headers["Content-Type"].startswith("text/plain")
        )

        metrics = response.get_data(as_text=True)
        self.assertIn("http_requests_total", metrics)
        self.assertIn("http_request_duration_seconds", metrics)
        self.assertIn("http_errors_total", metrics)
        self.assertIn('status="404"', metrics)


if __name__ == "__main__":
    unittest.main()
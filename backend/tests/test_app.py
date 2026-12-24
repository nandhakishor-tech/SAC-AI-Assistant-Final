import unittest
from unittest.mock import patch

from backend.app import create_app
from backend.services.groq_service import GroqRateLimitError, GroqTimeoutError


class ChatApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config.update(
            TESTING=True,
            GROQ_API_KEY="unit-test-key",
            GROQ_MODEL="unit-test-model",
            GROQ_TIMEOUT_MS=5000,
            GROQ_MAX_OUTPUT_TOKENS=256,
            GROQ_CACHE_TTL_SECONDS=0,
            CORS_MAX_AGE=600,
        )
        self.client = self.app.test_client()

    def test_health_check(self):
        response = self.client.get("/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["status"], "success")

    @patch("backend.routes.chat.generate_reply", return_value="Mock Groq response.")
    def test_chat_with_valid_message(self, generate_reply):
        response = self.client.post("/chat", json={"message": "Hello"})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json,
            {
                "status": "success",
                "reply": "Mock Groq response.",
            },
        )
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertIn("X-Response-Time-Ms", response.headers)
        generate_reply.assert_called_once_with(
            "Hello",
            api_key="unit-test-key",
            model="unit-test-model",
            timeout_ms=5000,
            max_output_tokens=256,
            cache_ttl_seconds=0,
        )

    def test_chat_rejects_missing_groq_api_key(self):
        self.app.config["GROQ_API_KEY"] = ""

        response = self.client.post("/chat", json={"message": "Hello"})

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json["status"], "error")

    @patch(
        "backend.routes.chat.generate_reply",
        side_effect=GroqTimeoutError(),
    )
    def test_chat_reports_groq_timeout(self, generate_reply):
        response = self.client.post("/chat", json={"message": "Hello"})

        self.assertEqual(response.status_code, 504)
        self.assertEqual(response.json["status"], "error")
        generate_reply.assert_called_once()

    @patch("backend.routes.chat.generate_reply")
    def test_chat_reports_groq_rate_limit(self, generate_reply):
        class UpstreamRateLimit(Exception):
            status_code = 429

        def raise_rate_limit(*args, **kwargs):
            raise GroqRateLimitError() from UpstreamRateLimit()

        generate_reply.side_effect = raise_rate_limit
        response = self.client.post("/chat", json={"message": "Hello"})

        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.json["status"], "error")
        self.assertEqual(response.headers.get("X-Groq-Status"), "429")
        self.assertIn("rate limiting", response.headers.get("X-Groq-Error", ""))

    def test_chat_rejects_empty_message(self):
        response = self.client.post("/chat", json={"message": "  "})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["status"], "error")

    def test_chat_rejects_missing_message(self):
        response = self.client.post("/chat", json={})

        self.assertEqual(response.status_code, 400)

    def test_chat_rejects_invalid_json(self):
        response = self.client.post(
            "/chat",
            data='{"message":',
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["status"], "error")

    def test_chat_rejects_non_json_content_type(self):
        response = self.client.post("/chat", data="message=Hello")

        self.assertEqual(response.status_code, 415)
        self.assertEqual(response.json["status"], "error")

    def test_cors_allows_local_preview_origin(self):
        response = self.client.options(
            "/chat",
            headers={
                "Origin": "http://127.0.0.1:8000",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://127.0.0.1:8000",
        )
        self.assertEqual(response.headers.get("Access-Control-Max-Age"), "600")

    def test_cors_does_not_allow_unconfigured_origin(self):
        response = self.client.options(
            "/chat",
            headers={
                "Origin": "https://unapproved.example",
                "Access-Control-Request-Method": "POST",
            },
        )

        self.assertNotIn("Access-Control-Allow-Origin", response.headers)


if __name__ == "__main__":
    unittest.main()

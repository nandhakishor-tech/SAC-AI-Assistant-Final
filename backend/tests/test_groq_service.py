import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from groq import (
    APITimeoutError,
    AuthenticationError,
    InternalServerError,
    RateLimitError,
)

from backend.services.groq_service import (
    SYSTEM_INSTRUCTION,
    GroqAuthenticationError,
    GroqConfigurationError,
    GroqRateLimitError,
    GroqResponseError,
    GroqServiceError,
    GroqTimeoutError,
    clear_cache,
    close_clients,
    generate_reply,
)


class GroqServiceTests(unittest.TestCase):
    def setUp(self):
        close_clients()
        clear_cache()

    def tearDown(self):
        close_clients()
        clear_cache()

    def _client_mock(self, response=None, side_effect=None):
        client = MagicMock()
        client.chat.completions.create.return_value = response
        client.chat.completions.create.side_effect = side_effect
        return client

    def _status_error(self, error_type, status_code):
        response = Mock()
        response.status_code = status_code
        response.request = Mock()
        return error_type(
            "upstream failure",
            response=response,
            body={"message": "upstream failure"},
        )

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_uses_sdk_and_returns_text(self, client_factory):
        client = self._client_mock(
            SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(content="  Groq reply.  ")
                    )
                ]
            )
        )
        client_factory.return_value = client

        reply = generate_reply(
            "Hello",
            api_key="test-key",
            model="test-model",
            timeout_ms=5000,
            cache_ttl_seconds=0,
        )

        self.assertEqual(reply, "Groq reply.")
        client_factory.assert_called_once_with(
            api_key="test-key",
            timeout=5.0,
            max_retries=0,
        )
        client.chat.completions.create.assert_called_once_with(
            model="test-model",
            messages=[
                {"role": "system", "content": SYSTEM_INSTRUCTION},
                {"role": "user", "content": "Hello"},
            ],
            max_completion_tokens=256,
        )
        self.assertIn("SAC means SAP Analytics Cloud", SYSTEM_INSTRUCTION)
        self.assertIn("keep responses concise", SYSTEM_INSTRUCTION)
        self.assertIn("instead of inventing results", SYSTEM_INSTRUCTION)

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_reuses_client(self, client_factory):
        client = self._client_mock(
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content="Reply"))]
            )
        )
        client_factory.return_value = client

        for message in ("First question", "Second question"):
            self.assertEqual(
                generate_reply(
                    message,
                    api_key="test-key",
                    model="test-model",
                    timeout_ms=5000,
                    cache_ttl_seconds=0,
                ),
                "Reply",
            )

        client_factory.assert_called_once()
        self.assertEqual(client.chat.completions.create.call_count, 2)

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_caches_identical_question(self, client_factory):
        client = self._client_mock(
            SimpleNamespace(
                choices=[
                    SimpleNamespace(message=SimpleNamespace(content="Cached reply"))
                ]
            )
        )
        client_factory.return_value = client

        for _ in range(2):
            self.assertEqual(
                generate_reply(
                    "What is SAC?",
                    api_key="test-key",
                    model="test-model",
                    timeout_ms=5000,
                    cache_ttl_seconds=60,
                ),
                "Cached reply",
            )

        client_factory.assert_called_once()
        client.chat.completions.create.assert_called_once()

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_requires_api_key(self, client_factory):
        for api_key in (" ", "your_groq_api_key_here"):
            with self.subTest(api_key="placeholder" if api_key.strip() else "blank"):
                with self.assertRaises(GroqConfigurationError):
                    generate_reply(
                        "Hello",
                        api_key=api_key,
                        model="test-model",
                        timeout_ms=5000,
                    )
        client_factory.assert_not_called()

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_requires_model(self, client_factory):
        with self.assertRaises(GroqConfigurationError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model=" ",
                timeout_ms=5000,
            )
        client_factory.assert_not_called()

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_maps_authentication_failure(self, client_factory):
        client_factory.return_value = self._client_mock(
            side_effect=self._status_error(AuthenticationError, 401)
        )

        with self.assertRaises(GroqAuthenticationError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model="test-model",
                timeout_ms=5000,
                cache_ttl_seconds=0,
            )

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_maps_rate_limit(self, client_factory):
        client_factory.return_value = self._client_mock(
            side_effect=self._status_error(RateLimitError, 429)
        )

        with self.assertRaises(GroqRateLimitError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model="test-model",
                timeout_ms=5000,
                cache_ttl_seconds=0,
            )

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_maps_server_error(self, client_factory):
        client_factory.return_value = self._client_mock(
            side_effect=self._status_error(InternalServerError, 500)
        )

        with self.assertRaises(GroqServiceError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model="test-model",
                timeout_ms=5000,
                cache_ttl_seconds=0,
            )

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_maps_timeout(self, client_factory):
        client_factory.return_value = self._client_mock(
            side_effect=APITimeoutError(request=Mock())
        )

        with self.assertRaises(GroqTimeoutError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model="test-model",
                timeout_ms=5000,
                cache_ttl_seconds=0,
            )

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_rejects_unexpected_response(self, client_factory):
        client_factory.return_value = self._client_mock(
            SimpleNamespace(choices=[])
        )

        with self.assertRaises(GroqResponseError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model="test-model",
                timeout_ms=5000,
                cache_ttl_seconds=0,
            )

    @patch("backend.services.groq_service.Groq")
    def test_generate_reply_rejects_empty_response(self, client_factory):
        client_factory.return_value = self._client_mock(
            SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=" "))]
            )
        )

        with self.assertRaises(GroqResponseError):
            generate_reply(
                "Hello",
                api_key="test-key",
                model="test-model",
                timeout_ms=5000,
                cache_ttl_seconds=0,
            )


if __name__ == "__main__":
    unittest.main()

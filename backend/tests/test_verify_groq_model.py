import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.config import Config
from backend.verify_groq_model import main


class VerifyGroqModelTests(unittest.TestCase):
    @patch("backend.verify_groq_model.Groq")
    def test_verifies_configured_model_from_response_data(self, groq_factory):
        client = MagicMock()
        client.models.list.return_value = SimpleNamespace(
            data=[SimpleNamespace(id="verified-model")]
        )
        groq_factory.return_value = client

        with (
            patch.object(Config, "GROQ_API_KEY", "test-key"),
            patch.object(Config, "GROQ_MODEL", "verified-model"),
            patch.object(Config, "GROQ_TIMEOUT_MS", 15000),
            redirect_stdout(StringIO()) as output,
        ):
            result = main()

        self.assertEqual(result, 0)
        self.assertIn("available", output.getvalue())
        client.close.assert_called_once()

    @patch("backend.verify_groq_model.Groq")
    def test_does_not_call_api_without_real_key(self, groq_factory):
        with (
            patch.object(Config, "GROQ_API_KEY", "your_groq_api_key_here"),
            patch.object(Config, "GROQ_MODEL", "verified-model"),
            redirect_stdout(StringIO()),
        ):
            result = main()

        self.assertEqual(result, 1)
        groq_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()

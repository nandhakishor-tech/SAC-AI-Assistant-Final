import unittest
from unittest.mock import patch

import requests

from backend.app import create_app
from backend.services.sac_service import (
    SACAuthenticationError,
    SACConfigurationError,
    SACResponseError,
    SACService,
    SACServiceError,
    SACTimeoutError,
)


class FakeResponse:
    def __init__(self, status_code=200, payload=None, json_error=None):
        self.status_code = status_code
        self._payload = payload
        self._json_error = json_error

    def json(self):
        if self._json_error:
            raise self._json_error
        return self._payload


class FakeSession:
    def __init__(
        self,
        *,
        token_response=None,
        stories_response=None,
        token_error=None,
        stories_error=None,
    ):
        self.token_response = token_response or FakeResponse(
            payload={"access_token": "mock-access-token"}
        )
        self.stories_response = stories_response or FakeResponse(payload=[])
        self.token_error = token_error
        self.stories_error = stories_error
        self.post_calls = []
        self.get_calls = []
        self.closed = False

    def post(self, *args, **kwargs):
        self.post_calls.append((args, kwargs))
        if self.token_error:
            raise self.token_error
        return self.token_response

    def get(self, *args, **kwargs):
        self.get_calls.append((args, kwargs))
        if self.stories_error:
            raise self.stories_error
        return self.stories_response

    def close(self):
        self.closed = True


def valid_config(**overrides):
    config = {
        "SAC_AUTH_MODE": "oauth_client_credentials",
        "SAC_LIVE_ACCESS_APPROVED": True,
        "SAC_API_BASE_URL": "https://tenant.api.eu10.sapanalytics.cloud",
        "SAC_API_ALLOWED_HOSTS": (
            "tenant.api.eu10.sapanalytics.cloud",
        ),
        "SAC_OAUTH_TOKEN_URL": "https://auth.example/token",
        "SAC_OAUTH_ALLOWED_HOSTS": ("auth.example",),
        "SAC_OAUTH_CLIENT_ID": "mock-client-id",
        "SAC_OAUTH_CLIENT_SECRET": "mock-client-secret",
        "SAC_OAUTH_CLIENT_AUTH_METHOD": "client_secret_basic",
        "SAC_OAUTH_SCOPE": "",
        "SAC_TIMEOUT_MS": 15000,
    }
    config.update(overrides)
    return config


class SACServiceTests(unittest.TestCase):
    def test_default_disabled_mode_does_not_make_requests(self):
        session = FakeSession()
        service = SACService(
            valid_config(
                SAC_AUTH_MODE="disabled",
                SAC_LIVE_ACCESS_APPROVED=False,
            ),
            session=session,
        )

        with self.assertRaises(SACConfigurationError):
            service.get_stories()

        self.assertEqual(session.post_calls, [])
        self.assertEqual(session.get_calls, [])

    def test_live_approval_disabled_does_not_make_requests(self):
        session = FakeSession()
        service = SACService(
            valid_config(SAC_LIVE_ACCESS_APPROVED=False),
            session=session,
        )

        with self.assertRaises(SACConfigurationError):
            service.get_stories()

        self.assertEqual(session.post_calls, [])
        self.assertEqual(session.get_calls, [])

    def test_missing_oauth_configuration_does_not_make_requests(self):
        session = FakeSession()
        service = SACService(
            valid_config(SAC_OAUTH_CLIENT_SECRET=""),
            session=session,
        )

        with self.assertRaises(SACConfigurationError):
            service.get_stories()

        self.assertEqual(session.post_calls, [])
        self.assertEqual(session.get_calls, [])

    def test_missing_host_allowlists_do_not_make_requests(self):
        for setting in (
            "SAC_API_ALLOWED_HOSTS",
            "SAC_OAUTH_ALLOWED_HOSTS",
        ):
            with self.subTest(setting=setting):
                session = FakeSession()
                service = SACService(valid_config(**{setting: ()}), session=session)

                with self.assertRaises(SACConfigurationError):
                    service.get_stories()

                self.assertEqual(session.post_calls, [])
                self.assertEqual(session.get_calls, [])

    def test_unapproved_api_host_is_rejected_before_token_request(self):
        session = FakeSession()
        service = SACService(
            valid_config(
                SAC_API_BASE_URL="https://unapproved.example",
                SAC_API_ALLOWED_HOSTS=("tenant.api.eu10.sapanalytics.cloud",),
            ),
            session=session,
        )

        with self.assertRaises(SACConfigurationError):
            service.get_stories()

        self.assertEqual(session.post_calls, [])
        self.assertEqual(session.get_calls, [])

    def test_unapproved_oauth_host_is_rejected_before_token_request(self):
        session = FakeSession()
        service = SACService(
            valid_config(
                SAC_OAUTH_TOKEN_URL="https://unapproved.example/token",
                SAC_OAUTH_ALLOWED_HOSTS=("auth.example",),
            ),
            session=session,
        )

        with self.assertRaises(SACConfigurationError):
            service.get_stories()

        self.assertEqual(session.post_calls, [])
        self.assertEqual(session.get_calls, [])

    def test_get_stories_preserves_response_array_and_unknown_fields(self):
        payload = [
            {
                "story-specific-field": {"future": True},
                "another-undocumented-field": [1, 2],
            },
            {"model-reference": {"opaque": "metadata"}},
        ]
        session = FakeSession(stories_response=FakeResponse(payload=payload))
        service = SACService(valid_config(), session=session)

        result = service.get_stories()

        self.assertEqual(result, payload)
        self.assertEqual(len(session.post_calls), 1)
        self.assertEqual(len(session.get_calls), 1)
        args, kwargs = session.get_calls[0]
        self.assertEqual(
            args[0],
            "https://tenant.api.eu10.sapanalytics.cloud/api/v1/stories",
        )
        self.assertEqual(
            kwargs["headers"]["Authorization"],
            "Bearer mock-access-token",
        )
        self.assertNotIn("x-csrf-token", kwargs["headers"])
        self.assertNotIn("x-sap-sac-custom-auth", kwargs["headers"])
        self.assertIsNone(kwargs["params"])
        self.assertFalse(kwargs["allow_redirects"])

    def test_include_models_is_forwarded_as_documented(self):
        session = FakeSession()
        service = SACService(valid_config(), session=session)

        service.get_stories(include_models=True)

        self.assertEqual(session.get_calls[0][1]["params"], {"include": "models"})

    def test_oauth_client_secret_post_is_configurable(self):
        session = FakeSession()
        service = SACService(
            valid_config(SAC_OAUTH_CLIENT_AUTH_METHOD="client_secret_post"),
            session=session,
        )

        service.get_stories()

        args, kwargs = session.post_calls[0]
        self.assertEqual(args[0], "https://auth.example/token")
        self.assertEqual(
            kwargs["data"],
            {
                "grant_type": "client_credentials",
                "client_id": "mock-client-id",
                "client_secret": "mock-client-secret",
            },
        )
        self.assertIsNone(kwargs["auth"])
        self.assertFalse(kwargs["allow_redirects"])

    def test_oauth_client_credentials_use_basic_auth_when_configured(self):
        session = FakeSession()
        service = SACService(valid_config(), session=session)

        service.get_stories()

        kwargs = session.post_calls[0][1]
        self.assertEqual(kwargs["auth"], ("mock-client-id", "mock-client-secret"))
        self.assertEqual(kwargs["data"], {"grant_type": "client_credentials"})

    def test_invalid_or_non_https_urls_are_rejected(self):
        for key, value in (
            ("SAC_API_BASE_URL", "http://tenant.example"),
            ("SAC_API_BASE_URL", "https://tenant.example/path"),
            ("SAC_OAUTH_TOKEN_URL", "http://auth.example/token"),
        ):
            with self.subTest(key=key, value=value):
                session = FakeSession()
                service = SACService(valid_config(**{key: value}), session=session)

                with self.assertRaises(SACConfigurationError):
                    service.get_stories()

                self.assertEqual(session.post_calls, [])
                self.assertEqual(session.get_calls, [])

    def test_approved_https_hosts_allow_both_requests(self):
        session = FakeSession()
        service = SACService(valid_config(), session=session)

        self.assertEqual(service.get_stories(), [])

        self.assertEqual(len(session.post_calls), 1)
        self.assertEqual(len(session.get_calls), 1)

    def test_redirects_are_not_followed_for_token_or_stories(self):
        token_redirect_session = FakeSession(
            token_response=FakeResponse(
                status_code=302,
                payload={"error": "sensitive redirect details"},
            )
        )
        token_service = SACService(valid_config(), session=token_redirect_session)

        with self.assertRaises(SACServiceError) as token_error:
            token_service.get_stories()

        self.assertNotIn("sensitive redirect details", str(token_error.exception))
        self.assertFalse(
            token_redirect_session.post_calls[0][1]["allow_redirects"]
        )
        self.assertEqual(token_redirect_session.get_calls, [])

        stories_redirect_session = FakeSession(
            stories_response=FakeResponse(
                status_code=302,
                payload={"access_token": "sensitive-token"},
            )
        )
        stories_service = SACService(
            valid_config(),
            session=stories_redirect_session,
        )

        with self.assertRaises(SACServiceError):
            stories_service.get_stories()

        self.assertFalse(
            stories_redirect_session.get_calls[0][1]["allow_redirects"]
        )

    def test_token_authentication_failure_is_mapped_safely(self):
        session = FakeSession(token_response=FakeResponse(status_code=401))
        service = SACService(valid_config(), session=session)

        with self.assertRaises(SACAuthenticationError) as context:
            service.get_stories()

        self.assertEqual(context.exception.upstream_status, 401)
        self.assertNotIn("mock-client-secret", context.exception.public_message)
        self.assertEqual(session.get_calls, [])

    def test_sac_permission_failure_is_mapped_safely(self):
        session = FakeSession(stories_response=FakeResponse(status_code=403))
        service = SACService(valid_config(), session=session)

        with self.assertRaises(SACAuthenticationError) as context:
            service.get_stories()

        self.assertEqual(context.exception.upstream_status, 403)

    def test_timeout_is_mapped(self):
        session = FakeSession(stories_error=requests.Timeout())
        service = SACService(valid_config(), session=session)

        with self.assertRaises(SACTimeoutError):
            service.get_stories()

    def test_server_error_is_mapped_without_upstream_body(self):
        secret = "sensitive-client-secret"
        access_token = "sensitive-access-token"
        session = FakeSession(
            stories_response=FakeResponse(
                status_code=500,
                payload={
                    "message": "sensitive upstream details",
                    "client_secret": secret,
                    "access_token": access_token,
                },
            )
        )
        service = SACService(
            valid_config(SAC_OAUTH_CLIENT_SECRET=secret),
            session=session,
        )

        with self.assertRaises(SACServiceError) as context:
            service.get_stories()

        self.assertEqual(context.exception.upstream_status, 500)
        message = str(context.exception) + context.exception.public_message
        for sensitive_value in (
            "sensitive upstream details",
            secret,
            access_token,
        ):
            self.assertNotIn(sensitive_value, message)

    def test_invalid_token_response_is_rejected(self):
        session = FakeSession(token_response=FakeResponse(payload={}))
        service = SACService(valid_config(), session=session)

        with self.assertRaises(SACResponseError):
            service.get_stories()

        self.assertEqual(session.get_calls, [])

    def test_non_array_or_invalid_json_response_is_rejected(self):
        responses = (
            FakeResponse(payload={"stories": []}),
            FakeResponse(json_error=ValueError("invalid JSON")),
        )
        for response in responses:
            with self.subTest(response=response):
                session = FakeSession(stories_response=response)
                service = SACService(valid_config(), session=session)

                with self.assertRaises(SACResponseError):
                    service.get_stories()

    def test_timeout_from_token_endpoint_is_mapped(self):
        session = FakeSession(token_error=requests.Timeout())
        service = SACService(valid_config(), session=session)

        with self.assertRaises(SACTimeoutError):
            service.get_stories()

        self.assertEqual(session.get_calls, [])


class SACStoriesRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config.update(
            TESTING=True,
            CORS_ORIGINS=("http://127.0.0.1:8000",),
            CORS_MAX_AGE=600,
        )
        self.client = self.app.test_client()

    @patch("backend.routes.sac.SACService")
    @patch("backend.routes.chat.generate_reply")
    def test_stories_route_returns_upstream_array_without_groq(
        self,
        generate_reply,
        service_factory,
    ):
        payload = [{"unrecognized-field": {"preserved": True}}]
        service = service_factory.return_value
        service.get_stories.return_value = payload

        response = self.client.get("/sac/stories")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json,
            {"status": "success", "data": payload},
        )
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")
        self.assertIn("X-Response-Time-Ms", response.headers)
        service.get_stories.assert_called_once_with(include_models=False)
        service.close.assert_called_once()
        generate_reply.assert_not_called()

    @patch("backend.routes.sac.SACService")
    def test_stories_route_forwards_include_models(self, service_factory):
        service_factory.return_value.get_stories.return_value = []

        response = self.client.get("/sac/stories?include=models")

        self.assertEqual(response.status_code, 200)
        service_factory.return_value.get_stories.assert_called_once_with(
            include_models=True
        )

    @patch("backend.routes.sac.SACService")
    def test_stories_route_rejects_unverified_query_parameters(
        self,
        service_factory,
    ):
        response = self.client.get("/sac/stories?page=2")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["status"], "error")
        service_factory.assert_not_called()

    @patch("backend.routes.sac.SACService")
    def test_stories_route_returns_safe_service_error(self, service_factory):
        service_factory.return_value.get_stories.side_effect = (
            SACAuthenticationError(upstream_status=403)
        )

        response = self.client.get("/sac/stories")

        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json["status"], "error")
        self.assertNotIn("secret", response.get_data(as_text=True).lower())
        self.assertEqual(response.headers.get("X-SAC-Status"), "403")
        self.assertEqual(response.headers.get("Cache-Control"), "no-store")

    @patch("backend.services.sac_service.requests.Session")
    def test_route_does_not_expose_upstream_error_body_or_credentials(
        self,
        session_factory,
    ):
        client_secret = "mock-client-secret-value"
        access_token = "mock-access-token-value"
        session_factory.return_value = FakeSession(
            stories_response=FakeResponse(
                status_code=500,
                payload={
                    "message": "private SAC diagnostic",
                    "client_secret": client_secret,
                    "access_token": access_token,
                },
            )
        )
        self.app.config.update(valid_config(SAC_OAUTH_CLIENT_SECRET=client_secret))

        response = self.client.get("/sac/stories")
        response_text = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 502)
        for sensitive_value in (
            "private SAC diagnostic",
            client_secret,
            access_token,
        ):
            self.assertNotIn(sensitive_value, response_text)

    def test_stories_route_cors_uses_configured_origin(self):
        response = self.client.options(
            "/sac/stories",
            headers={
                "Origin": "http://127.0.0.1:8000",
                "Access-Control-Request-Method": "GET",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers.get("Access-Control-Allow-Origin"),
            "http://127.0.0.1:8000",
        )

    @patch("backend.services.sac_service.requests.Session")
    def test_stories_route_is_disabled_without_auth_approval(
        self,
        session_factory,
    ):
        self.app.config["SAC_AUTH_MODE"] = "disabled"

        response = self.client.get("/sac/stories")

        self.assertEqual(response.status_code, 503)
        session = session_factory.return_value
        session.post.assert_not_called()
        session.get.assert_not_called()


if __name__ == "__main__":
    unittest.main()

import re
from urllib.parse import urlsplit

import requests

STORIES_PATH = "/api/v1/stories"
_OAUTH_CLIENT_AUTH_METHODS = {
    "client_secret_basic",
    "client_secret_post",
}
_HOST_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


class SACServiceError(Exception):
    status_code = 502
    public_message = "The SAP Analytics Cloud service request failed."

    def __init__(self, *, upstream_status=None):
        super().__init__(self.public_message)
        self.upstream_status = upstream_status


class SACConfigurationError(SACServiceError):
    status_code = 503
    public_message = "SAP Analytics Cloud access is not configured or enabled."


class SACAuthenticationError(SACServiceError):
    public_message = "SAP Analytics Cloud authentication or authorization failed."


class SACTimeoutError(SACServiceError):
    status_code = 504
    public_message = "The SAP Analytics Cloud request timed out."


class SACResponseError(SACServiceError):
    public_message = "SAP Analytics Cloud returned an unexpected response."


class SACService:
    def __init__(self, config, session=None):
        self._config = config
        self._session = session if session is not None else requests.Session()
        self._owns_session = session is None

    def close(self):
        if self._owns_session:
            self._session.close()

    def get_stories(self, *, include_models=False):
        self._validate_configuration()
        token = self._get_access_token()
        base_url = self._validated_url(
            self._config.get("SAC_API_BASE_URL"),
            self._config.get("SAC_API_ALLOWED_HOSTS"),
            allow_path=False,
        )
        params = {"include": "models"} if include_models else None

        try:
            response = self._session.get(
                f"{base_url.rstrip('/')}{STORIES_PATH}",
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Bearer {token}",
                },
                params=params,
                timeout=self._timeout_seconds(),
                allow_redirects=False,
            )
        except requests.Timeout as error:
            raise SACTimeoutError() from error
        except requests.RequestException as error:
            raise SACServiceError() from error

        self._raise_for_upstream_status(response.status_code)
        data = self._read_json(response)
        if not isinstance(data, list):
            raise SACResponseError(upstream_status=response.status_code)

        return data

    def _get_access_token(self):
        token_url = self._validated_url(
            self._config.get("SAC_OAUTH_TOKEN_URL"),
            self._config.get("SAC_OAUTH_ALLOWED_HOSTS"),
            allow_path=True,
        )
        client_id = self._config.get("SAC_OAUTH_CLIENT_ID", "").strip()
        client_secret = self._config.get("SAC_OAUTH_CLIENT_SECRET", "").strip()
        auth_method = self._config.get(
            "SAC_OAUTH_CLIENT_AUTH_METHOD", ""
        ).strip().lower()
        scope = self._config.get("SAC_OAUTH_SCOPE", "").strip()

        if (
            not client_id
            or not client_secret
            or auth_method not in _OAUTH_CLIENT_AUTH_METHODS
        ):
            raise SACConfigurationError()

        form_data = {"grant_type": "client_credentials"}
        if scope:
            form_data["scope"] = scope
        auth = None
        if auth_method == "client_secret_basic":
            auth = (client_id, client_secret)
        else:
            form_data["client_id"] = client_id
            form_data["client_secret"] = client_secret

        try:
            response = self._session.post(
                token_url,
                data=form_data,
                auth=auth,
                headers={"Accept": "application/json"},
                timeout=self._timeout_seconds(),
                allow_redirects=False,
            )
        except requests.Timeout as error:
            raise SACTimeoutError() from error
        except requests.RequestException as error:
            raise SACServiceError() from error

        self._raise_for_upstream_status(response.status_code)
        token_response = self._read_json(response)
        access_token = (
            token_response.get("access_token")
            if isinstance(token_response, dict)
            else None
        )
        if not isinstance(access_token, str) or not access_token.strip():
            raise SACResponseError(upstream_status=response.status_code)

        return access_token.strip()

    def _validate_configuration(self):
        auth_mode = self._config.get("SAC_AUTH_MODE", "disabled").strip().lower()
        if (
            auth_mode != "oauth_client_credentials"
            or self._config.get("SAC_LIVE_ACCESS_APPROVED") is not True
        ):
            raise SACConfigurationError()
        self._validated_url(
            self._config.get("SAC_API_BASE_URL"),
            self._config.get("SAC_API_ALLOWED_HOSTS"),
            allow_path=False,
        )
        self._validated_url(
            self._config.get("SAC_OAUTH_TOKEN_URL"),
            self._config.get("SAC_OAUTH_ALLOWED_HOSTS"),
            allow_path=True,
        )
        client_id = self._config.get("SAC_OAUTH_CLIENT_ID", "").strip()
        client_secret = self._config.get("SAC_OAUTH_CLIENT_SECRET", "").strip()
        auth_method = self._config.get(
            "SAC_OAUTH_CLIENT_AUTH_METHOD", ""
        ).strip().lower()
        if (
            not client_id
            or not client_secret
            or auth_method not in _OAUTH_CLIENT_AUTH_METHODS
        ):
            raise SACConfigurationError()
        self._timeout_seconds()

    @staticmethod
    def _validated_url(value, allowed_hosts, *, allow_path):
        if not isinstance(value, str) or not value.strip():
            raise SACConfigurationError()
        approved_hosts = SACService._normalize_allowlist(allowed_hosts)
        if not approved_hosts:
            raise SACConfigurationError()

        try:
            parsed = urlsplit(value.strip())
            valid_path = allow_path or parsed.path in ("", "/")
            port = parsed.port
            normalized_host = SACService._normalize_host(parsed.hostname)
            if (
                parsed.scheme.lower() != "https"
                or parsed.username
                or parsed.password
                or parsed.query
                or parsed.fragment
                or not valid_path
                or (port is not None and port != 443)
                or normalized_host not in approved_hosts
            ):
                raise SACConfigurationError()
        except ValueError as error:
            raise SACConfigurationError() from error

        return value.strip().rstrip("/") if not allow_path else value.strip()

    @staticmethod
    def _normalize_allowlist(value):
        if isinstance(value, str):
            entries = value.split(",")
        elif isinstance(value, (tuple, list, set, frozenset)):
            entries = value
        else:
            raise SACConfigurationError()

        hosts = set()
        for entry in entries:
            if not isinstance(entry, str) or not entry.strip():
                raise SACConfigurationError()
            hosts.add(SACService._normalize_host(entry.strip()))
        return hosts

    @staticmethod
    def _normalize_host(value):
        if not isinstance(value, str):
            raise SACConfigurationError()
        host = value.strip().lower().rstrip(".")
        if not host or len(host) > 253:
            raise SACConfigurationError()
        labels = host.split(".")
        if any(not _HOST_LABEL.fullmatch(label) for label in labels):
            raise SACConfigurationError()
        return host

    def _timeout_seconds(self):
        try:
            timeout_ms = int(self._config["SAC_TIMEOUT_MS"])
        except (KeyError, TypeError, ValueError) as error:
            raise SACConfigurationError() from error
        if timeout_ms <= 0:
            raise SACConfigurationError()
        return timeout_ms / 1000

    @staticmethod
    def _read_json(response):
        try:
            return response.json()
        except (ValueError, requests.exceptions.JSONDecodeError) as error:
            raise SACResponseError(
                upstream_status=response.status_code
            ) from error

    @staticmethod
    def _raise_for_upstream_status(status_code):
        if status_code in (401, 403):
            raise SACAuthenticationError(upstream_status=status_code)
        if status_code < 200 or status_code >= 300:
            raise SACServiceError(upstream_status=status_code)

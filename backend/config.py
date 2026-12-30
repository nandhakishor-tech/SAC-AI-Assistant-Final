import os

from dotenv import load_dotenv

load_dotenv()


def _int_env(name, default, minimum=None):
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    if minimum is not None and value < minimum:
        return default
    return value


def _bool_env(name, default=False):
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized in {"true", "1", "yes", "on"}:
        return True
    if normalized in {"false", "0", "no", "off", ""}:
        return False
    return default


def _csv_env(name):
    return tuple(
        value.strip()
        for value in os.getenv(name, "").split(",")
        if value.strip()
    )


class Config:
    DEBUG = os.getenv("FLASK_DEBUG", "false").strip().lower() == "true"
    CORS_ORIGINS = tuple(
        origin.strip().rstrip("/")
        for origin in os.getenv(
            "CORS_ORIGINS",
            "http://localhost:8000,http://127.0.0.1:8000",
        ).split(",")
        if origin.strip()
    )
    CORS_MAX_AGE = _int_env("CORS_MAX_AGE", 600, minimum=0)
    MAX_CONTENT_LENGTH = 16 * 1024
    GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    GROQ_MODEL = os.getenv("GROQ_MODEL", "").strip()
    GROQ_TIMEOUT_MS = _int_env("GROQ_TIMEOUT_MS", 15000, minimum=1)
    GROQ_MAX_OUTPUT_TOKENS = _int_env(
        "GROQ_MAX_OUTPUT_TOKENS", 256, minimum=1
    )
    GROQ_CACHE_TTL_SECONDS = _int_env(
        "GROQ_CACHE_TTL_SECONDS", 120, minimum=0
    )
    SAC_AUTH_MODE = os.getenv("SAC_AUTH_MODE", "disabled").strip().lower()
    SAC_LIVE_ACCESS_APPROVED = _bool_env(
        "SAC_LIVE_ACCESS_APPROVED", default=False
    )
    SAC_API_BASE_URL = os.getenv("SAC_API_BASE_URL", "").strip()
    SAC_API_ALLOWED_HOSTS = _csv_env("SAC_API_ALLOWED_HOSTS")
    SAC_OAUTH_TOKEN_URL = os.getenv("SAC_OAUTH_TOKEN_URL", "").strip()
    SAC_OAUTH_ALLOWED_HOSTS = _csv_env("SAC_OAUTH_ALLOWED_HOSTS")
    SAC_OAUTH_CLIENT_ID = os.getenv("SAC_OAUTH_CLIENT_ID", "").strip()
    SAC_OAUTH_CLIENT_SECRET = os.getenv("SAC_OAUTH_CLIENT_SECRET", "").strip()
    SAC_OAUTH_CLIENT_AUTH_METHOD = os.getenv(
        "SAC_OAUTH_CLIENT_AUTH_METHOD", ""
    ).strip().lower()
    SAC_OAUTH_SCOPE = os.getenv("SAC_OAUTH_SCOPE", "").strip()
    SAC_TIMEOUT_MS = _int_env("SAC_TIMEOUT_MS", 15000, minimum=1)

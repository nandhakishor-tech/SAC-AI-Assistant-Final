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
    SAC_API_BASE_URL = os.getenv("SAC_API_BASE_URL", "").strip()
    SAC_OAUTH_TOKEN_URL = os.getenv("SAC_OAUTH_TOKEN_URL", "").strip()
    SAC_OAUTH_CLIENT_ID = os.getenv("SAC_OAUTH_CLIENT_ID", "").strip()
    SAC_OAUTH_CLIENT_SECRET = os.getenv("SAC_OAUTH_CLIENT_SECRET", "").strip()
    SAC_OAUTH_CLIENT_AUTH_METHOD = os.getenv(
        "SAC_OAUTH_CLIENT_AUTH_METHOD", ""
    ).strip().lower()
    SAC_OAUTH_SCOPE = os.getenv("SAC_OAUTH_SCOPE", "").strip()
    SAC_TIMEOUT_MS = _int_env("SAC_TIMEOUT_MS", 15000, minimum=1)

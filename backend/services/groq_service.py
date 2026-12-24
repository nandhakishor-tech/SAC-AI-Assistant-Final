import threading
import time
from collections import OrderedDict

from groq import (
    APIConnectionError,
    APIError,
    APIStatusError,
    APITimeoutError,
    AuthenticationError,
    Groq,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)

SYSTEM_INSTRUCTION = (
    "You are the AI assistant for an SAP Analytics Cloud (SAC) project. "
    "In this context, SAC means SAP Analytics Cloud; do not list unrelated "
    "meanings unless asked. Answer in a business analytics context and keep "
    "responses concise unless the user asks for detail. You have no access to "
    "the user's SAC tenant, stories, models, or data tools. For "
    "tenant-specific questions, say that live SAC data is not connected "
    "instead of inventing results."
)

_MAX_CACHED_CLIENTS = 4
_MAX_CACHE_ENTRIES = 64

_client_lock = threading.Lock()
_clients = OrderedDict()

_cache_lock = threading.Lock()
_reply_cache = OrderedDict()


class GroqServiceError(Exception):
    status_code = 502
    public_message = "The Groq service could not complete the request."


class GroqConfigurationError(GroqServiceError):
    status_code = 503
    public_message = (
        "Groq is not configured. Set GROQ_API_KEY and a verified GROQ_MODEL."
    )


class GroqAuthenticationError(GroqServiceError):
    status_code = 503
    public_message = "Groq rejected the backend credentials. Check GROQ_API_KEY."


class GroqTimeoutError(GroqServiceError):
    status_code = 504
    public_message = "The Groq request timed out. Please try again."


class GroqRateLimitError(GroqServiceError):
    status_code = 429
    public_message = (
        "Groq is rate limiting requests. Wait a moment or check your API quota."
    )


class GroqResponseError(GroqServiceError):
    public_message = "Groq returned an unexpected response."


def _get_client(api_key, timeout_ms):
    key = (api_key, timeout_ms)
    with _client_lock:
        client = _clients.get(key)
        if client is not None:
            _clients.move_to_end(key)
            return client

        if len(_clients) >= _MAX_CACHED_CLIENTS:
            _, oldest_client = _clients.popitem(last=False)
            oldest_client.close()

        client = Groq(
            api_key=api_key,
            timeout=timeout_ms / 1000,
            max_retries=0,
        )
        _clients[key] = client
        return client


def close_clients():
    with _client_lock:
        for client in _clients.values():
            client.close()
        _clients.clear()


def _cached_reply(key, ttl_seconds):
    if ttl_seconds <= 0:
        return None
    with _cache_lock:
        entry = _reply_cache.get(key)
        if entry is None:
            return None
        expires_at, reply = entry
        if expires_at <= time.monotonic():
            del _reply_cache[key]
            return None
        _reply_cache.move_to_end(key)
        return reply


def _store_reply(key, reply, ttl_seconds):
    if ttl_seconds <= 0:
        return
    with _cache_lock:
        _reply_cache[key] = (time.monotonic() + ttl_seconds, reply)
        _reply_cache.move_to_end(key)
        while len(_reply_cache) > _MAX_CACHE_ENTRIES:
            _reply_cache.popitem(last=False)


def clear_cache():
    with _cache_lock:
        _reply_cache.clear()


def generate_reply(
    message,
    *,
    api_key,
    model,
    timeout_ms,
    max_output_tokens=256,
    cache_ttl_seconds=120,
):
    if (
        not api_key
        or not api_key.strip()
        or api_key.strip() == "your_groq_api_key_here"
    ):
        raise GroqConfigurationError()
    if (
        not model
        or not model.strip()
        or timeout_ms <= 0
        or max_output_tokens <= 0
    ):
        raise GroqConfigurationError()

    ttl = max(0, cache_ttl_seconds)
    cache_key = (message, model, max_output_tokens)
    cached = _cached_reply(cache_key, ttl)
    if cached is not None:
        return cached

    try:
        client = _get_client(api_key, timeout_ms)
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_INSTRUCTION},
                {"role": "user", "content": message},
            ],
            max_completion_tokens=max_output_tokens,
        )
    except APITimeoutError as error:
        raise GroqTimeoutError() from error
    except (AuthenticationError, PermissionDeniedError) as error:
        raise GroqAuthenticationError() from error
    except RateLimitError as error:
        raise GroqRateLimitError() from error
    except NotFoundError as error:
        raise GroqConfigurationError() from error
    except APIStatusError as error:
        raise GroqServiceError() from error
    except APIConnectionError as error:
        raise GroqServiceError() from error
    except APIError as error:
        raise GroqResponseError() from error

    try:
        reply = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError) as error:
        raise GroqResponseError() from error

    if not isinstance(reply, str) or not reply.strip():
        raise GroqResponseError()

    reply = reply.strip()
    _store_reply(cache_key, reply, ttl)
    return reply

import time

from flask import Blueprint, current_app, jsonify, request

if __package__ and "." in __package__:
    from ..services.groq_service import GroqServiceError, generate_reply
else:
    from services.groq_service import GroqServiceError, generate_reply

chat_bp = Blueprint("chat", __name__)


@chat_bp.after_request
def add_response_headers(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@chat_bp.post("/chat")
def chat():
    payload = request.get_json()
    if not isinstance(payload, dict):
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Request body must be a JSON object.",
                }
            ),
            400,
        )

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "The message field must be a non-empty string.",
                }
            ),
            400,
        )

    started_at = time.monotonic()
    try:
        reply = generate_reply(
            message.strip(),
            api_key=current_app.config["GROQ_API_KEY"],
            model=current_app.config["GROQ_MODEL"],
            timeout_ms=current_app.config["GROQ_TIMEOUT_MS"],
            max_output_tokens=current_app.config["GROQ_MAX_OUTPUT_TOKENS"],
            cache_ttl_seconds=current_app.config["GROQ_CACHE_TTL_SECONDS"],
        )
    except GroqServiceError as error:
        cause = error.__cause__
        upstream_status = getattr(cause, "status_code", None)
        current_app.logger.warning(
            "Groq generation failed after %d ms (service_error=%s, cause=%s, upstream_status=%s).",
            (time.monotonic() - started_at) * 1000,
            type(error).__name__,
            type(cause).__name__ if cause else "none",
            upstream_status if upstream_status is not None else "unknown",
        )
        response = jsonify({"status": "error", "message": error.public_message})
        response.status_code = error.status_code
        response.headers["X-Response-Time-Ms"] = str(
            round((time.monotonic() - started_at) * 1000)
        )
        if upstream_status is not None:
            response.headers["X-Groq-Status"] = str(upstream_status)
        response.headers["X-Groq-Error"] = error.public_message
        return response

    duration_ms = round((time.monotonic() - started_at) * 1000)
    current_app.logger.info("Groq generation completed in %d ms", duration_ms)
    response = jsonify({"status": "success", "reply": reply})
    response.headers["X-Response-Time-Ms"] = str(duration_ms)
    return response

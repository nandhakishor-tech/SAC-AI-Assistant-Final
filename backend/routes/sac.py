import time

from flask import Blueprint, current_app, jsonify, request

if __package__ and "." in __package__:
    from ..services.sac_service import SACService, SACServiceError
else:
    from services.sac_service import SACService, SACServiceError

sac_bp = Blueprint("sac", __name__)


@sac_bp.after_request
def add_response_headers(response):
    response.headers["Cache-Control"] = "no-store"
    return response


@sac_bp.get("/sac/stories")
def list_stories():
    unsupported_parameters = set(request.args) - {"include"}
    include_values = request.args.getlist("include")
    if unsupported_parameters or len(include_values) > 1:
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Only include=models is supported.",
                }
            ),
            400,
        )

    include_value = include_values[0] if include_values else None
    if include_value not in (None, "models"):
        return (
            jsonify(
                {
                    "status": "error",
                    "message": "Only include=models is supported.",
                }
            ),
            400,
        )

    started_at = time.monotonic()
    service = SACService(current_app.config)
    try:
        data = service.get_stories(include_models=include_value == "models")
    except SACServiceError as error:
        current_app.logger.warning(
            "SAC stories request failed (service_error=%s, upstream_status=%s).",
            type(error).__name__,
            error.upstream_status
            if error.upstream_status is not None
            else "unknown",
        )
        response = jsonify(
            {"status": "error", "message": error.public_message}
        )
        response.status_code = error.status_code
        response.headers["X-Response-Time-Ms"] = str(
            round((time.monotonic() - started_at) * 1000)
        )
        if error.upstream_status is not None:
            response.headers["X-SAC-Status"] = str(error.upstream_status)
        return response
    finally:
        service.close()

    response = jsonify({"status": "success", "data": data})
    response.headers["X-Response-Time-Ms"] = str(
        round((time.monotonic() - started_at) * 1000)
    )
    return response

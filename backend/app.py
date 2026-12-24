from flask import Flask, jsonify
from flask_cors import CORS
from werkzeug.exceptions import HTTPException

if __package__:
    from .config import Config
    from .routes.chat import chat_bp
    from .routes.sac import sac_bp
else:
    from config import Config
    from routes.chat import chat_bp
    from routes.sac import sac_bp


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    CORS(
        app,
        resources={
            r"/chat": {
                "origins": app.config["CORS_ORIGINS"],
                "max_age": app.config["CORS_MAX_AGE"],
            },
            r"/sac/stories": {
                "origins": app.config["CORS_ORIGINS"],
                "max_age": app.config["CORS_MAX_AGE"],
            },
        },
    )
    app.register_blueprint(chat_bp)
    app.register_blueprint(sac_bp)

    @app.get("/health")
    def health():
        return jsonify(
            {
                "status": "success",
                "message": "SAC AI Assistant backend is running",
            }
        )

    @app.errorhandler(HTTPException)
    def handle_http_error(error):
        messages = {
            400: "Request body must contain valid JSON.",
            404: "Endpoint not found.",
            405: "Method not allowed.",
            413: "Request body is too large.",
            415: "Content-Type must be application/json.",
        }
        response = error.get_response()
        response.set_data(
            app.json.dumps(
                {
                    "status": "error",
                    "message": messages.get(error.code, "Request failed."),
                }
            )
        )
        response.content_type = "application/json"
        return response

    return app


app = create_app()


if __name__ == "__main__":
    app.run()

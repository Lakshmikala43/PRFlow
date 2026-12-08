"""Flask application factory for PRFlow."""

from pathlib import Path
from typing import Any, Dict, Optional

from flask import Flask, jsonify, send_from_directory
from flask_cors import CORS

from backend.app.config import Config
from backend.models.database import init_db
from backend.routes.api import api_bp


def create_app(config_overrides: Optional[Dict[str, Any]] = None) -> Flask:
    """Create and configure the PRFlow Flask application."""
    dist_dir = (Config.BASE_DIR / "frontend" / "dist").resolve()
    app = Flask(__name__, static_folder=None)
    app.config.from_object(Config)
    if config_overrides:
        app.config.update(config_overrides)

    init_db(app.config["DATABASE_PATH"])

    CORS(
        app,
        resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}},
        supports_credentials=False,
    )

    app.register_blueprint(api_bp)

    @app.route("/", defaults={"path": ""})
    @app.route("/<path:path>")
    def serve_frontend(path: str):
        if path == "api" or path.startswith("api/"):
            return jsonify({"error": "Endpoint not found", "status_code": 404}), 404
        if dist_dir.exists():
            if path:
                candidate = (dist_dir / path).resolve()
                try:
                    candidate.relative_to(dist_dir)
                    if candidate.is_file():
                        return send_from_directory(str(dist_dir), path)
                except ValueError:
                    pass
            index_file = dist_dir / "index.html"
            if index_file.is_file():
                return send_from_directory(str(dist_dir), "index.html")
        return jsonify({"service": "PRFlow Backend", "status": "ok"}), 200

    @app.errorhandler(404)
    def not_found(_err):
        return jsonify({"error": "Endpoint not found", "status_code": 404}), 404

    @app.errorhandler(500)
    def server_error(_err):
        return jsonify({"error": "Internal server error", "status_code": 500}), 500

    return app

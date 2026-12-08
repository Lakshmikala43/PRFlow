"""Entrypoint to launch the PRFlow Flask backend server."""

from backend.app import create_app
from backend.app.config import Config

app = create_app()

if __name__ == "__main__":
    app.run(
        host=Config.BACKEND_HOST,
        port=Config.BACKEND_PORT,
        debug=Config.FLASK_DEBUG,
    )

"""Pytest fixtures for PRFlow backend and Git automation tests."""

import sys
from pathlib import Path
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from backend.app import create_app
from backend.models.database import init_db


@pytest.fixture()
def temp_db(tmp_path):
    """Provide an isolated initialized SQLite database path."""
    db_file = tmp_path / "test_prflow.db"
    init_db(str(db_file))
    return str(db_file)


@pytest.fixture()
def app(tmp_path, temp_db, monkeypatch):
    """Create a Flask test app backed by a temporary database and clone directory."""
    clone_dir = tmp_path / "clones"
    clone_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr("backend.app.config.Config.DATABASE_PATH", temp_db)
    monkeypatch.setattr("backend.app.config.Config.REPO_CLONE_DIR", str(clone_dir))
    monkeypatch.setattr("backend.app.config.Config.GITHUB_TOKEN", "")
    flask_app = create_app(
        {
            "TESTING": True,
            "DATABASE_PATH": temp_db,
            "REPO_CLONE_DIR": str(clone_dir),
        }
    )
    return flask_app


@pytest.fixture()
def client(app):
    """Flask test client."""
    return app.test_client()

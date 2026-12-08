"""Application configuration for PRFlow."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


class Config:
    """Centralized PRFlow configuration loaded from environment variables."""

    BASE_DIR = BASE_DIR
    SECRET_KEY = os.getenv("SECRET_KEY", "prflow-dev-secret-change-in-production")
    FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    BACKEND_HOST = os.getenv("BACKEND_HOST", "127.0.0.1")
    BACKEND_PORT = int(os.getenv("BACKEND_PORT", "5000"))

    DATABASE_PATH = str(
        (BASE_DIR / os.getenv("DATABASE_PATH", "database/prflow.db")).resolve()
        if not os.path.isabs(os.getenv("DATABASE_PATH", "database/prflow.db"))
        else Path(os.getenv("DATABASE_PATH"))
    )
    REPO_CLONE_DIR = str(
        (BASE_DIR / os.getenv("REPO_CLONE_DIR", "tmp_repos")).resolve()
        if not os.path.isabs(os.getenv("REPO_CLONE_DIR", "tmp_repos"))
        else Path(os.getenv("REPO_CLONE_DIR"))
    )
    LOG_DIR = str(
        (BASE_DIR / os.getenv("LOG_DIR", "logs")).resolve()
        if not os.path.isabs(os.getenv("LOG_DIR", "logs"))
        else Path(os.getenv("LOG_DIR"))
    )

    DEFAULT_PR_COUNT = int(os.getenv("DEFAULT_PR_COUNT", "100"))
    DEFAULT_BATCH_SIZE = int(os.getenv("DEFAULT_BATCH_SIZE", "10"))
    MAX_PR_COUNT = int(os.getenv("MAX_PR_COUNT", "500"))

    CORS_ORIGINS = [
        origin.strip()
        for origin in os.getenv(
            "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        ).split(",")
        if origin.strip()
    ]

    GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip()
    GITHUB_CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "").strip()
    GITHUB_CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "").strip()
    PRFLOW_ENCRYPTION_KEY = os.getenv("PRFLOW_ENCRYPTION_KEY", "").strip()

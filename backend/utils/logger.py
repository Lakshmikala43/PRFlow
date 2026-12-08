"""Structured logging setup with automatic token redaction."""

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

from backend.utils.security import redact_secrets


class RedactingFormatter(logging.Formatter):
    """Logging formatter that redacts sensitive tokens from log records."""

    def format(self, record: logging.LogRecord) -> str:
        formatted = super().format(record)
        return redact_secrets(formatted)


def get_logger(name: str = "prflow") -> logging.Logger:
    """Configure and return an application logger."""
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger

    base_dir = Path(__file__).resolve().parent.parent.parent
    raw_log_dir = os.getenv("LOG_DIR", "logs")
    log_dir = Path(raw_log_dir) if os.path.isabs(raw_log_dir) else (base_dir / raw_log_dir)

    logger.setLevel(logging.INFO)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "prflow.log"

    formatter = RedactingFormatter(
        "%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    file_handler = RotatingFileHandler(
        log_file, maxBytes=5 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(formatter)

    stream_handler = logging.StreamHandler()
    stream_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(stream_handler)
    logger.propagate = False
    return logger

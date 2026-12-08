"""Input validation helpers for PRFlow API endpoints."""

from typing import Any, List, Tuple

ALLOWED_CATEGORIES = [
    "Code Quality",
    "Documentation",
    "Unit Testing",
    "Bug Fixes",
    "Refactoring",
    "Security Improvements",
]


def validate_pr_count(raw_count: Any, default: int = 100, max_count: int = 500) -> int:
    """Validate and coerce requested PR count."""
    if raw_count is None or raw_count == "":
        return default
    if isinstance(raw_count, bool):
        raise ValueError("Number of Pull Requests must be an integer.")
    try:
        count = int(raw_count)
    except (TypeError, ValueError) as exc:
        raise ValueError("Number of Pull Requests must be a valid integer.") from exc

    if count < 1 or count > max_count:
        raise ValueError(f"Number of Pull Requests must be between 1 and {max_count}.")
    return count


def validate_batch_size(raw_size: Any, default: int = 10) -> int:
    """Validate batch size for PR publishing."""
    if raw_size is None or raw_size == "":
        return default
    if isinstance(raw_size, bool):
        raise ValueError("Batch size must be an integer.")
    try:
        size = int(raw_size)
    except (TypeError, ValueError) as exc:
        raise ValueError("Batch size must be a valid integer.") from exc
    if size < 1 or size > 50:
        raise ValueError("Batch size must be between 1 and 50.")
    return size


def validate_categories(raw_categories: Any) -> List[str]:
    """Validate selected improvement categories."""
    if not raw_categories:
        return list(ALLOWED_CATEGORIES)
    if not isinstance(raw_categories, list):
        raise ValueError("Categories must be provided as a list.")
    cleaned: List[str] = []
    for cat in raw_categories:
        if not isinstance(cat, str) or cat not in ALLOWED_CATEGORIES:
            raise ValueError(f"Unsupported improvement category: {cat}")
        if cat not in cleaned:
            cleaned.append(cat)
    if not cleaned:
        raise ValueError("At least one improvement category must be selected.")
    return cleaned


def validate_github_token(raw_token: Any) -> str:
    """Validate basic shape of a GitHub Personal Access Token or OAuth token."""
    if not raw_token or not isinstance(raw_token, str):
        raise ValueError("GitHub access token is required.")
    token = raw_token.strip()
    if len(token) < 10 or any(ch.isspace() for ch in token):
        raise ValueError("Invalid GitHub access token format.")
    return token


def validate_pagination(page: Any, per_page: Any) -> Tuple[int, int]:
    """Validate pagination query parameters."""
    try:
        p = max(1, int(page or 1))
        pp = min(200, max(1, int(per_page or 50)))
    except (TypeError, ValueError) as exc:
        raise ValueError("Invalid pagination parameters.") from exc
    return p, pp

"""Security helpers for URL validation, secret redaction, and token encryption."""

import os
import re
from pathlib import Path
from typing import Iterable, Optional, Tuple
from urllib.parse import urlparse

from cryptography.fernet import Fernet, InvalidToken

OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
TOKEN_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{10,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{10,}"),
    re.compile(r"x-access-token:[^@\s]+@"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]+", re.IGNORECASE),
]


def redact_secrets(text: Optional[str], extra_secrets: Optional[Iterable[str]] = None) -> str:
    """Scrub GitHub tokens and credential strings from logs and error messages."""
    if not text:
        return ""
    sanitized = str(text)
    if extra_secrets:
        for secret in extra_secrets:
            if secret and len(secret) >= 6:
                sanitized = sanitized.replace(secret, "***REDACTED***")
    for pattern in TOKEN_PATTERNS:
        if pattern.pattern.startswith("x-access-token"):
            sanitized = pattern.sub("x-access-token:***REDACTED***@", sanitized)
        elif pattern.pattern.startswith("Bearer"):
            sanitized = pattern.sub("Bearer ***REDACTED***", sanitized)
        else:
            sanitized = pattern.sub("***REDACTED***", sanitized)
    return sanitized


def parse_github_repo_url(raw_url: str) -> Tuple[str, str, str]:
    """
    Validate and extract (owner, repo_name, normalized_url) from a GitHub repository URL.

    Raises ValueError on malformed, non-GitHub, or unsafe URLs.
    """
    if not raw_url or not isinstance(raw_url, str):
        raise ValueError("Repository URL is required.")

    cleaned = raw_url.strip()
    if any(ch in cleaned for ch in ["\n", "\r", "\t", " ", ";", "|", "&", "`", "$", "<", ">"]):
        raise ValueError("Repository URL contains invalid characters.")

    parsed = urlparse(cleaned)
    if parsed.scheme not in ("https", "http"):
        raise ValueError("Repository URL must start with https://github.com/.")
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        raise ValueError("Only github.com repository URLs are supported.")
    if parsed.query or parsed.fragment:
        raise ValueError("Repository URL must not include query parameters or fragments.")

    path_parts = [p for p in parsed.path.split("/") if p]
    if len(path_parts) < 2:
        raise ValueError("Repository URL must follow https://github.com/owner/repository-name.")
    if len(path_parts) > 2:
        # Reject URLs pointing to /issues, /pulls, /tree/main etc. to ensure exact repo URL
        raise ValueError("Please enter the root repository URL (https://github.com/owner/repository-name).")

    owner, repo = path_parts[0], path_parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]

    if not OWNER_RE.match(owner):
        raise ValueError(f"Invalid GitHub owner name: {owner}")
    if not REPO_RE.match(repo) or repo in (".", "..") or ".." in repo:
        raise ValueError(f"Invalid GitHub repository name: {repo}")

    normalized_url = f"https://github.com/{owner}/{repo}"
    return owner, repo, normalized_url


def sanitize_branch_name(branch_name: str) -> str:
    """Validate and return a safe Git branch name."""
    if not branch_name or not isinstance(branch_name, str):
        raise ValueError("Branch name is required.")
    cleaned = branch_name.strip()
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._/-]{1,120}$", cleaned):
        raise ValueError(f"Unsafe branch name: {branch_name}")
    if ".." in cleaned or "//" in cleaned or cleaned.endswith("/") or cleaned.endswith(".lock"):
        raise ValueError(f"Invalid branch name structure: {branch_name}")
    return cleaned


def mask_token(token: Optional[str]) -> str:
    """Return a non-sensitive masked preview of a token."""
    if not token:
        return ""
    if len(token) <= 8:
        return "*" * len(token)
    return f"{token[:4]}...{token[-4:]}"


class TokenCipher:
    """Encrypts and decrypts GitHub tokens at rest using Fernet symmetric encryption."""

    def __init__(self, key_file: Optional[Path] = None, env_key: Optional[str] = None):
        raw_key = (env_key or os.getenv("PRFLOW_ENCRYPTION_KEY", "")).strip()
        if raw_key:
            key_bytes = raw_key.encode("utf-8")
        else:
            if key_file is None:
                key_file = Path(__file__).resolve().parent.parent.parent / "database" / ".prflow_secret.key"
            key_file.parent.mkdir(parents=True, exist_ok=True)
            if key_file.exists():
                key_bytes = key_file.read_bytes().strip()
            else:
                key_bytes = Fernet.generate_key()
                key_file.write_bytes(key_bytes)
        self._fernet = Fernet(key_bytes)

    def encrypt(self, plaintext: str) -> str:
        """Encrypt a plaintext token string."""
        if not plaintext:
            return ""
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt(self, ciphertext: str) -> str:
        """Decrypt an encrypted token string."""
        if not ciphertext:
            return ""
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Stored GitHub token could not be decrypted. Please reconnect GitHub.") from exc

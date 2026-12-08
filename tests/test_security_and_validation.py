"""Tests for URL validation, input validators, token encryption, and secret redaction."""

import pytest
from cryptography.fernet import Fernet

from backend.utils.security import (
    TokenCipher,
    mask_token,
    parse_github_repo_url,
    redact_secrets,
    sanitize_branch_name,
)
from backend.utils.validators import (
    validate_batch_size,
    validate_categories,
    validate_github_token,
    validate_pr_count,
)


def test_parse_valid_github_urls():
    owner, repo, norm = parse_github_repo_url("https://github.com/octocat/Hello-World")
    assert owner == "octocat"
    assert repo == "Hello-World"
    assert norm == "https://github.com/octocat/Hello-World"

    owner2, repo2, norm2 = parse_github_repo_url("https://github.com/my-org/my.repo.git")
    assert owner2 == "my-org"
    assert repo2 == "my.repo"
    assert norm2 == "https://github.com/my-org/my.repo"


@pytest.mark.parametrize(
    "bad_url",
    [
        "",
        "http://gitlab.com/user/repo",
        "https://github.com/only-owner",
        "https://github.com/user/repo/issues/1",
        "https://github.com/user/repo?tab=readme",
        "https://github.com/user/repo;rm -rf /",
        "ftp://github.com/user/repo",
        "https://github.com/user/..",
    ],
)
def test_parse_invalid_github_urls(bad_url):
    with pytest.raises(ValueError):
        parse_github_repo_url(bad_url)


def test_pr_count_defaults_to_100_and_validates():
    assert validate_pr_count(None) == 100
    assert validate_pr_count("") == 100
    assert validate_pr_count("25") == 25
    with pytest.raises(ValueError):
        validate_pr_count(0)
    with pytest.raises(ValueError):
        validate_pr_count(501)
    with pytest.raises(ValueError):
        validate_pr_count("abc")
    with pytest.raises(ValueError):
        validate_pr_count(True)


def test_batch_size_and_categories_validation():
    assert validate_batch_size(None) == 10
    assert validate_batch_size(5) == 5
    with pytest.raises(ValueError):
        validate_batch_size(0)

    cats = validate_categories(["Code Quality", "Security Improvements", "Code Quality"])
    assert cats == ["Code Quality", "Security Improvements"]
    with pytest.raises(ValueError):
        validate_categories(["Invalid Category"])


def test_token_validation_masking_redaction_and_encryption(tmp_path):
    assert validate_github_token("ghp_1234567890abcdef") == "ghp_1234567890abcdef"
    with pytest.raises(ValueError):
        validate_github_token("short")

    assert mask_token("ghp_1234567890abcdef") == "ghp_...cdef"
    redacted = redact_secrets("fatal: https://x-access-token:ghp_secretToken12345@github.com/a/b")
    assert "ghp_secretToken12345" not in redacted
    assert "***REDACTED***" in redacted

    key = Fernet.generate_key().decode("utf-8")
    cipher = TokenCipher(key_file=tmp_path / "k.key", env_key=key)
    enc = cipher.encrypt("ghp_super_secret_token_999")
    assert "ghp_super_secret_token_999" not in enc
    assert cipher.decrypt(enc) == "ghp_super_secret_token_999"


def test_sanitize_branch_name():
    assert sanitize_branch_name("prflow/code-quality-123") == "prflow/code-quality-123"
    with pytest.raises(ValueError):
        sanitize_branch_name("prflow/../main")
    with pytest.raises(ValueError):
        sanitize_branch_name("bad branch name")

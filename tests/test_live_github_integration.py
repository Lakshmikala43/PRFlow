"""
Live GitHub Integration Test (requires a dedicated test repository).

To run against an actual GitHub test repository:
  set PRFLOW_TEST_TOKEN=ghp_your_token
  set PRFLOW_TEST_REPO=https://github.com/your-user/your-test-repo
  pytest tests/test_live_github_integration.py -v
"""

import os
import pytest

from backend.services.github_service import GitHubService
from backend.utils.security import parse_github_repo_url

TEST_TOKEN = os.getenv("PRFLOW_TEST_TOKEN", "").strip()
TEST_REPO = os.getenv("PRFLOW_TEST_REPO", "").strip()


@pytest.mark.skipif(
    not (TEST_TOKEN and TEST_REPO),
    reason="Set PRFLOW_TEST_TOKEN and PRFLOW_TEST_REPO to run live GitHub integration tests.",
)
def test_live_github_auth_and_repository_access():
    owner, repo, _ = parse_github_repo_url(TEST_REPO)
    gh = GitHubService(TEST_TOKEN)

    user = gh.verify_user()
    assert user["username"]

    repo_meta = gh.get_repository(owner, repo)
    assert repo_meta["full_name"].lower() == f"{owner}/{repo}".lower()
    assert repo_meta["has_push_access"] is True

    counts = gh.get_pr_counts(owner, repo)
    assert counts["existing_total_prs"] >= 0

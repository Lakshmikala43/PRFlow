"""GitHub REST API integration service with rate-limit handling and error recovery."""

import time
from typing import Any, Dict, List, Optional
import requests

from backend.utils.logger import get_logger
from backend.utils.security import redact_secrets

logger = get_logger("prflow.github")


class GitHubAPIError(Exception):
    """Structured exception for GitHub REST API failures."""

    def __init__(
        self,
        message: str,
        status_code: int = 500,
        is_rate_limit: bool = False,
        retry_after: int = 0,
    ):
        super().__init__(redact_secrets(message))
        self.message = redact_secrets(message)
        self.status_code = status_code
        self.is_rate_limit = is_rate_limit
        self.retry_after = retry_after


class GitHubService:
    """Wrapper around the GitHub REST API v3."""

    BASE_URL = "https://api.github.com"

    def __init__(self, token: str, timeout: int = 30):
        self.token = token.strip()
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "PRFlow-Automation/1.0",
            }
        )

    def _request(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
        max_retries: int = 2,
    ) -> requests.Response:
        url = f"{self.BASE_URL}{path}" if path.startswith("/") else path
        attempt = 0

        while True:
            attempt += 1
            try:
                resp = self.session.request(
                    method=method,
                    url=url,
                    params=params,
                    json=json_body,
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                safe_msg = redact_secrets(str(exc), [self.token])
                if attempt <= max_retries:
                    time.sleep(1.5 * attempt)
                    continue
                raise GitHubAPIError(
                    f"Network error communicating with GitHub: {safe_msg}",
                    status_code=503,
                ) from exc

            # Rate-limit detection
            remaining = resp.headers.get("X-RateLimit-Remaining")
            retry_after = resp.headers.get("Retry-After")
            reset_ts = resp.headers.get("X-RateLimit-Reset")

            if resp.status_code in (403, 429) and (
                remaining == "0"
                or retry_after is not None
                or "rate limit" in resp.text.lower()
            ):
                wait_seconds = 60
                if retry_after and retry_after.isdigit():
                    wait_seconds = int(retry_after)
                elif reset_ts and reset_ts.isdigit():
                    wait_seconds = max(1, int(reset_ts) - int(time.time()))

                if wait_seconds <= 15 and attempt <= max_retries:
                    logger.warning("GitHub API rate limit hit; waiting %ss", wait_seconds)
                    time.sleep(wait_seconds + 1)
                    continue

                raise GitHubAPIError(
                    f"GitHub API rate limit exceeded. Retry after {wait_seconds} seconds.",
                    status_code=429,
                    is_rate_limit=True,
                    retry_after=wait_seconds,
                )

            if resp.status_code == 401:
                raise GitHubAPIError(
                    "GitHub authentication failed. Verify your Personal Access Token is valid and not expired.",
                    status_code=401,
                )

            if resp.status_code == 403:
                msg = self._extract_error_message(resp)
                raise GitHubAPIError(
                    f"GitHub permission denied: {msg}",
                    status_code=403,
                )

            if resp.status_code == 404:
                raise GitHubAPIError(
                    "Repository or GitHub resource not found. Check the URL and token permissions for private repos.",
                    status_code=404,
                )

            if resp.status_code >= 500 and attempt <= max_retries:
                time.sleep(1.5 * attempt)
                continue

            if not resp.ok:
                msg = self._extract_error_message(resp)
                raise GitHubAPIError(msg, status_code=resp.status_code)

            return resp

    @staticmethod
    def _extract_error_message(resp: requests.Response) -> str:
        try:
            payload = resp.json()
            msg = payload.get("message", resp.text)
            errors = payload.get("errors")
            if errors:
                details = "; ".join(
                    e.get("message", str(e)) if isinstance(e, dict) else str(e)
                    for e in errors
                )
                return f"{msg} ({details})"
            return msg
        except ValueError:
            return resp.text or f"GitHub API returned HTTP {resp.status_code}"

    def verify_user(self) -> Dict[str, Any]:
        """Verify token against GET /user and return profile + granted scopes."""
        resp = self._request("GET", "/user")
        data = resp.json()
        scopes = resp.headers.get("X-OAuth-Scopes", "")
        return {
            "github_id": data["id"],
            "username": data["login"],
            "display_name": data.get("name") or data["login"],
            "email": data.get("email") or "",
            "avatar_url": data.get("avatar_url") or "",
            "profile_url": data.get("html_url") or "",
            "scopes": scopes,
            "rate_limit_remaining": resp.headers.get("X-RateLimit-Remaining"),
        }

    def get_repository(self, owner: str, repo: str) -> Dict[str, Any]:
        """Fetch repository details and verify write/push permissions."""
        resp = self._request("GET", f"/repos/{owner}/{repo}")
        data = resp.json()
        permissions = data.get("permissions") or {}
        has_push = bool(
            permissions.get("push")
            or permissions.get("admin")
            or permissions.get("maintain")
        )
        return {
            "github_repo_id": data["id"],
            "owner": data["owner"]["login"],
            "name": data["name"],
            "full_name": data["full_name"],
            "html_url": data["html_url"],
            "clone_url": data["clone_url"],
            "default_branch": data.get("default_branch", "main"),
            "description": data.get("description") or "",
            "language": data.get("language") or "",
            "is_private": bool(data.get("private", False)),
            "has_push_access": has_push,
            "permissions": permissions,
            "stars_count": data.get("stargazers_count", 0),
            "forks_count": data.get("forks_count", 0),
        }

    def get_pr_counts(self, owner: str, repo: str) -> Dict[str, int]:
        """Fetch accurate existing open and closed PR counts via GitHub Search API."""
        open_resp = self._request(
            "GET",
            "/search/issues",
            params={"q": f"repo:{owner}/{repo} is:pr is:open", "per_page": 1},
        )
        closed_resp = self._request(
            "GET",
            "/search/issues",
            params={"q": f"repo:{owner}/{repo} is:pr is:closed", "per_page": 1},
        )
        open_count = int(open_resp.json().get("total_count", 0))
        closed_count = int(closed_resp.json().get("total_count", 0))
        return {
            "existing_open_prs": open_count,
            "existing_closed_prs": closed_count,
            "existing_total_prs": open_count + closed_count,
        }

    def list_existing_pull_requests(
        self, owner: str, repo: str, state: str = "all", max_items: int = 200
    ) -> List[Dict[str, Any]]:
        """List pull requests on GitHub for duplicate detection and status sync."""
        prs: List[Dict[str, Any]] = []
        page = 1
        while len(prs) < max_items:
            per_page = min(100, max_items - len(prs))
            resp = self._request(
                "GET",
                f"/repos/{owner}/{repo}/pulls",
                params={"state": state, "per_page": per_page, "page": page, "sort": "created", "direction": "desc"},
            )
            batch = resp.json()
            if not batch:
                break
            prs.extend(batch)
            if len(batch) < per_page:
                break
            page += 1
        return prs

    def get_pull_request(self, owner: str, repo: str, pr_number: int) -> Dict[str, Any]:
        """Fetch a single pull request from GitHub and normalize open/closed/merged state."""
        resp = self._request("GET", f"/repos/{owner}/{repo}/pulls/{pr_number}")
        pr = resp.json()
        normalized_status = "merged" if pr.get("merged_at") else pr.get("state", "open")
        return {
            "github_pr_id": pr["id"],
            "pr_number": pr["number"],
            "title": pr["title"],
            "html_url": pr["html_url"],
            "status": normalized_status,
            "branch_name": pr["head"]["ref"],
            "base_branch": pr["base"]["ref"],
            "github_created_at": pr.get("created_at"),
            "merged_at": pr.get("merged_at"),
            "closed_at": pr.get("closed_at"),
        }

    def create_pull_request(
        self,
        owner: str,
        repo: str,
        title: str,
        head: str,
        base: str,
        body: str,
    ) -> Dict[str, Any]:
        """Create an actual Pull Request via POST /repos/{owner}/{repo}/pulls."""
        resp = self._request(
            "POST",
            f"/repos/{owner}/{repo}/pulls",
            json_body={
                "title": title,
                "head": head,
                "base": base,
                "body": body,
                "maintainer_can_modify": True,
            },
        )
        pr = resp.json()
        return {
            "github_pr_id": pr["id"],
            "pr_number": pr["number"],
            "title": pr["title"],
            "html_url": pr["html_url"],
            "status": "merged" if pr.get("merged_at") else pr.get("state", "open"),
            "branch_name": pr["head"]["ref"],
            "base_branch": pr["base"]["ref"],
            "github_created_at": pr.get("created_at"),
            "merged_at": pr.get("merged_at"),
            "closed_at": pr.get("closed_at"),
        }

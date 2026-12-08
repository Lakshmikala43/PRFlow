"""End-to-end API tests covering GitHub auth, repo validation, batch approval, PR creation, and errors."""

from pathlib import Path
from git import Repo

from backend.services.github_service import GitHubAPIError


def _init_local_bare_repo(tmp_path: Path) -> str:
    bare = tmp_path / "upstream.git"
    work = tmp_path / "work"
    Repo.init(bare, bare=True, initial_branch="main")
    repo = Repo.init(work, initial_branch="main")
    (work / "service.py").write_text(
        "import json\nimport os\n\ndef load_item(raw):\n    try:\n        return json.loads(raw)\n    except:\n        return None\n",
        encoding="utf-8",
    )
    (work / "README.md").write_text("# Sample Project\n", encoding="utf-8")
    repo.index.add(["service.py", "README.md"])
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "Owner")
        cw.set_value("user", "email", "owner@example.com")
    repo.index.commit("seed")
    repo.create_remote("origin", str(bare)).push(refspec="main:main")
    return str(bare)


def test_github_auth_and_error_handling(client, monkeypatch):
    # Invalid token format
    resp = client.post("/api/github/connect", json={"token": "bad"})
    assert resp.status_code == 400

    # GitHub 401 failure
    def fake_verify_fail(self):
        raise GitHubAPIError("GitHub authentication failed.", status_code=401)

    monkeypatch.setattr("backend.services.github_service.GitHubService.verify_user", fake_verify_fail)
    resp = client.post("/api/github/connect", json={"token": "ghp_invalidToken123456"})
    assert resp.status_code == 401
    assert "authentication failed" in resp.get_json()["error"].lower()

    # Valid GitHub connection — token must NEVER be returned
    monkeypatch.setattr(
        "backend.services.github_service.GitHubService.verify_user",
        lambda self: {
            "github_id": 42,
            "username": "octodev",
            "display_name": "Octo Dev",
            "email": "octo@example.com",
            "avatar_url": "https://avatars.githubusercontent.com/u/42",
            "profile_url": "https://github.com/octodev",
            "scopes": "repo",
        },
    )
    resp = client.post("/api/github/connect", json={"token": "ghp_validSecretToken9999"})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["connected"] is True
    assert body["username"] == "octodev"
    assert "ghp_validSecretToken9999" not in str(body)
    assert body["token_preview"] == "ghp_...9999"


def test_full_api_workflow_batch_approval_and_pr_creation(client, tmp_path, monkeypatch):
    bare_url = _init_local_bare_repo(tmp_path)

    # 1. Connect GitHub
    monkeypatch.setattr(
        "backend.services.github_service.GitHubService.verify_user",
        lambda self: {
            "github_id": 99,
            "username": "octodev",
            "display_name": "Octo Dev",
            "email": "octo@example.com",
            "avatar_url": "",
            "profile_url": "https://github.com/octodev",
            "scopes": "repo",
        },
    )
    assert client.post("/api/github/connect", json={"token": "ghp_validSecretToken9999"}).status_code == 200

    # 2. Invalid repo URL
    bad = client.post("/api/repository/validate", json={"repository_url": "https://gitlab.com/a/b"})
    assert bad.status_code == 400

    # 3. Validate real repo metadata (backed by local bare git repo for clone/push)
    monkeypatch.setattr(
        "backend.services.github_service.GitHubService.get_repository",
        lambda self, owner, repo: {
            "github_repo_id": 777,
            "owner": owner,
            "name": repo,
            "full_name": f"{owner}/{repo}",
            "html_url": f"https://github.com/{owner}/{repo}",
            "clone_url": bare_url,
            "default_branch": "main",
            "description": "Test repo",
            "language": "Python",
            "is_private": False,
            "has_push_access": True,
            "stars_count": 5,
            "forks_count": 1,
        },
    )
    monkeypatch.setattr(
        "backend.services.github_service.GitHubService.get_pr_counts",
        lambda self, owner, repo: {
            "existing_open_prs": 2,
            "existing_closed_prs": 4,
            "existing_total_prs": 6,
        },
    )
    monkeypatch.setattr(
        "backend.services.github_service.GitHubService.list_existing_pull_requests",
        lambda self, owner, repo, state="all", max_items=200: [],
    )

    val_resp = client.post(
        "/api/repository/validate",
        json={"repository_url": "https://github.com/octodev/sample-repo"},
    )
    assert val_resp.status_code == 200
    assert val_resp.get_json()["repository"]["default_branch"] == "main"

    # 4. Analyze repo with default PR count (100)
    analyze_resp = client.post(
        "/api/repository/analyze",
        json={"repository_url": "https://github.com/octodev/sample-repo"},
    )
    assert analyze_resp.status_code == 200
    analyze_data = analyze_resp.get_json()
    assert analyze_data["requested_count"] == 100
    assert analyze_data["valid_proposals_count"] >= 2
    job_id = analyze_data["job"]["id"]
    proposal_ids = [p["id"] for p in analyze_data["proposals"]]

    # 5. Preview changes
    prev_resp = client.post("/api/improvements/preview", json={"job_id": job_id})
    assert prev_resp.status_code == 200
    assert len(prev_resp.get_json()["proposals"]) == len(proposal_ids)

    # 6. Prepare batches (batch_size=2 to test multiple batch gates)
    gen_resp = client.post(
        "/api/pull-requests/generate",
        json={
            "job_id": job_id,
            "approved_proposal_ids": proposal_ids,
            "batch_size": 2,
        },
    )
    assert gen_resp.status_code == 200
    gen_data = gen_resp.get_json()
    assert gen_data["job"]["status"] == "awaiting_batch_approval"
    batch_1 = gen_data["batches"][0]
    assert batch_1["status"] == "awaiting_approval"

    # 7. Approve Batch 1 synchronously & mock GitHub PR creation response
    pr_counter = {"n": 100}

    def fake_create_pr(self, owner, repo, title, head, base, body):
        pr_counter["n"] += 1
        num = pr_counter["n"]
        return {
            "github_pr_id": 9000 + num,
            "pr_number": num,
            "title": title,
            "html_url": f"https://github.com/{owner}/{repo}/pull/{num}",
            "status": "open",
            "branch_name": head,
            "base_branch": base,
            "github_created_at": "2026-12-07T16:00:00Z",
            "merged_at": None,
            "closed_at": None,
        }

    monkeypatch.setattr(
        "backend.services.github_service.GitHubService.create_pull_request",
        fake_create_pr,
    )

    approve_resp = client.post(
        f"/api/pull-requests/batches/{batch_1['id']}/approve",
        json={"async": False},
    )
    assert approve_resp.status_code == 200
    after_b1 = approve_resp.get_json()
    assert after_b1["job"]["created_prs_count"] == batch_1["planned_count"]

    # 8. Verify PRs, Analytics, and Activity Logs endpoints
    prs_resp = client.get("/api/pull-requests")
    assert prs_resp.status_code == 200
    assert len(prs_resp.get_json()["pull_requests"]) == batch_1["planned_count"]

    analytics_resp = client.get("/api/dashboard/analytics")
    assert analytics_resp.status_code == 200
    summary = analytics_resp.get_json()["summary"]
    assert summary["prflow_total_prs"] == batch_1["planned_count"]
    assert summary["existing_total_prs"] == 6

    logs_resp = client.get("/api/activity-logs")
    assert logs_resp.status_code == 200
    assert len(logs_resp.get_json()["logs"]) >= 3

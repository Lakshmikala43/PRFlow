"""Tests for real Git branch/commit/push operations, code analysis, validation, and duplicate prevention."""

from pathlib import Path
import pytest
from git import Repo

from backend.services.analyzer_service import analyze_repository, validate_proposal_change
from backend.services.git_service import GitOperationError, GitService
from backend.utils.validators import ALLOWED_CATEGORIES


def _create_sample_remote_repo(tmp_path: Path) -> Path:
    """Create a real bare Git remote and seed it with realistic Python/JS/config files."""
    bare_dir = tmp_path / "remote.git"
    seed_dir = tmp_path / "seed"
    Repo.init(bare_dir, bare=True, initial_branch="main")
    repo = Repo.init(seed_dir, initial_branch="main")

    (seed_dir / "README.md").write_text("# Demo Repo\n", encoding="utf-8")
    (seed_dir / "app.py").write_text(
        "import os\n"
        "import sys\n"
        "import requests\n\n"
        "def fetch_status(url):\n"
        "    try:\n"
        "        r = requests.get(url)\n"
        "        return r.status_code\n"
        "    except:\n"
        "        return 500\n",
        encoding="utf-8",
    )
    (seed_dir / "helpers.py").write_text(
        "def is_even(n: int) -> bool:\n"
        "    if n % 2 == 0:\n"
        "        return True\n"
        "    else:\n"
        "        return False\n\n"
        "def check_val(x):\n"
        "    if x == None:\n"
        "        return 0\n"
        "    return x\n",
        encoding="utf-8",
    )
    (seed_dir / "widget.js").write_text(
        "export function openHelp(url) {\n"
        "  return '<a href=\"' + url + '\" target=\"_blank\">Help</a>';\n"
        "}\n",
        encoding="utf-8",
    )

    repo.index.add(["README.md", "app.py", "helpers.py", "widget.js"])
    with repo.config_writer() as cw:
        cw.set_value("user", "name", "Seed Author")
        cw.set_value("user", "email", "seed@example.com")
    repo.index.commit("Initial seed commit")
    origin = repo.create_remote("origin", str(bare_dir))
    origin.push(refspec="main:main")
    return bare_dir


def test_analyzer_and_real_git_branch_commit_push(tmp_path):
    bare_dir = _create_sample_remote_repo(tmp_path)
    git_svc = GitService(clone_root=str(tmp_path / "clones"))
    cloned_path = git_svc.clone_or_refresh(
        clone_url=str(bare_dir),
        owner="tester",
        repo_name="demo",
        default_branch="main",
    )
    assert (cloned_path / "app.py").exists()

    analysis = analyze_repository(
        repo_root=cloned_path,
        repository_id=1,
        repo_full_name="tester/demo",
        categories=ALLOWED_CATEGORIES,
        requested_count=100,
    )
    proposals = analysis["proposals"]
    assert len(proposals) >= 4
    # Fewer than 100 valid improvements exist in this tiny repo, so it must NOT pad fake ones
    assert len(proposals) < 100

    # Pick one proposal and execute real branch creation, validation, commit, and push to bare remote
    prop = proposals[0]
    patch = prop["patch_payload"]
    sha = git_svc.create_branch_commit_and_push(
        repo_path=cloned_path,
        base_branch="main",
        new_branch=prop["branch_name"],
        rel_file_path=patch["file_path"],
        new_content=patch["new_content"],
        original_sha256=patch.get("original_sha256"),
        action=patch["action"],
        commit_message=prop["commit_message"],
        author_name="PRFlow Tester",
        author_email="tester@users.noreply.github.com",
        validator_fn=lambda root, tgt: validate_proposal_change(
            root, tgt, patch["validation_type"]
        ),
    )
    assert len(sha) == 40

    # Verify branch exists on bare remote and main branch was untouched
    bare_repo = Repo(bare_dir)
    remote_heads = {h.name for h in bare_repo.heads}
    assert prop["branch_name"] in remote_heads
    assert bare_repo.heads["main"].commit.hexsha != sha


def test_duplicate_pr_prevention_and_empty_commit_guard(tmp_path):
    bare_dir = _create_sample_remote_repo(tmp_path)
    git_svc = GitService(clone_root=str(tmp_path / "clones"))
    cloned_path = git_svc.clone_or_refresh(
        clone_url=str(bare_dir),
        owner="tester",
        repo_name="demo",
        default_branch="main",
    )

    first = analyze_repository(
        repo_root=cloned_path,
        repository_id=1,
        repo_full_name="tester/demo",
        categories=ALLOWED_CATEGORIES,
        requested_count=100,
    )
    existing_hashes = {p["proposal_hash"] for p in first["proposals"]}
    existing_branches = {p["branch_name"] for p in first["proposals"]}
    existing_titles = {p["title"].strip().lower() for p in first["proposals"]}

    # Second pass with first pass hashes/branches/titles must NEVER repeat any proposal from first pass
    second = analyze_repository(
        repo_root=cloned_path,
        repository_id=1,
        repo_full_name="tester/demo",
        categories=ALLOWED_CATEGORIES,
        requested_count=100,
        existing_hashes=existing_hashes,
        existing_branches=existing_branches,
        existing_titles=existing_titles,
    )
    second_hashes = {p["proposal_hash"] for p in second["proposals"]}
    second_branches = {p["branch_name"] for p in second["proposals"]}
    assert second_hashes.isdisjoint(existing_hashes)
    assert second_branches.isdisjoint(existing_branches)

    # Once all candidate improvements have been consumed, analysis returns 0 duplicates
    accumulated_hashes = set(existing_hashes) | second_hashes
    accumulated_branches = set(existing_branches) | second_branches
    accumulated_titles = set(existing_titles) | {p["title"].strip().lower() for p in second["proposals"]}
    while True:
        nxt = analyze_repository(
            repo_root=cloned_path,
            repository_id=1,
            repo_full_name="tester/demo",
            categories=ALLOWED_CATEGORIES,
            requested_count=100,
            existing_hashes=accumulated_hashes,
            existing_branches=accumulated_branches,
            existing_titles=accumulated_titles,
        )
        if nxt["valid_proposals_count"] == 0:
            break
        nxt_hashes = {p["proposal_hash"] for p in nxt["proposals"]}
        assert nxt_hashes.isdisjoint(accumulated_hashes)
        accumulated_hashes |= nxt_hashes
        accumulated_branches |= {p["branch_name"] for p in nxt["proposals"]}
        accumulated_titles |= {p["title"].strip().lower() for p in nxt["proposals"]}

    final = analyze_repository(
        repo_root=cloned_path,
        repository_id=1,
        repo_full_name="tester/demo",
        categories=ALLOWED_CATEGORIES,
        requested_count=100,
        existing_hashes=accumulated_hashes,
        existing_branches=accumulated_branches,
        existing_titles=accumulated_titles,
    )
    assert final["valid_proposals_count"] == 0

    # Refusing empty commit (identical file content)
    readme_text = (cloned_path / "README.md").read_text(encoding="utf-8")
    with pytest.raises(GitOperationError, match="No changes detected"):
        git_svc.create_branch_commit_and_push(
            repo_path=cloned_path,
            base_branch="main",
            new_branch="prflow/empty-check",
            rel_file_path="README.md",
            new_content=readme_text,
            original_sha256=None,
            action="modify_file",
            commit_message="Empty test",
            author_name="Tester",
            author_email="t@example.com",
        )

    # Refusing direct commit to default branch
    with pytest.raises(GitOperationError, match="default branch"):
        git_svc.create_branch_commit_and_push(
            repo_path=cloned_path,
            base_branch="main",
            new_branch="main",
            rel_file_path="README.md",
            new_content="# Updated\n",
            original_sha256=None,
            action="modify_file",
            commit_message="Direct main",
            author_name="Tester",
            author_email="t@example.com",
        )

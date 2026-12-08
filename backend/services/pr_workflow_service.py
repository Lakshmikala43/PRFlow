"""Orchestration service for GitHub connection, analysis, batch approval, and real PR creation."""

import json
import math
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.app.config import Config
from backend.models.repositories import (
    ActivityLogModel,
    GenerationBatchModel,
    GenerationJobModel,
    GitHubConnectionModel,
    ImprovementProposalModel,
    PullRequestModel,
    RepositoryModel,
    UserModel,
)
from backend.services.analyzer_service import analyze_repository, validate_proposal_change
from backend.services.git_service import GitOperationError, GitService
from backend.services.github_service import GitHubAPIError, GitHubService
from backend.utils.logger import get_logger
from backend.utils.security import TokenCipher, mask_token, parse_github_repo_url, redact_secrets

logger = get_logger("prflow.workflow")

# Track active background worker threads and per-repository locks
_JOB_THREADS: Dict[int, threading.Thread] = {}
_REPO_LOCKS: Dict[int, threading.Lock] = {}
_JOB_LOCK = threading.Lock()


def _get_repo_lock(repo_id: int) -> threading.Lock:
    with _JOB_LOCK:
        if repo_id not in _REPO_LOCKS:
            _REPO_LOCKS[repo_id] = threading.Lock()
        return _REPO_LOCKS[repo_id]


class WorkflowError(Exception):
    """Domain error with an HTTP status code."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _get_cipher() -> TokenCipher:
    return TokenCipher(env_key=Config.PRFLOW_ENCRYPTION_KEY)


def get_active_github_credentials(db_path: Optional[str]) -> Dict[str, Any]:
    """Retrieve the active GitHub user and decrypted token (never exposed to frontend)."""
    conn = GitHubConnectionModel.get_active_connection(db_path)
    if conn:
        cipher = _get_cipher()
        token = cipher.decrypt(conn["encrypted_token"])
        return {
            "user_id": conn["user_id"],
            "username": conn["username"],
            "display_name": conn.get("display_name") or conn["username"],
            "avatar_url": conn.get("avatar_url") or "",
            "profile_url": conn.get("profile_url") or "",
            "token_preview": conn["token_preview"],
            "auth_type": conn["auth_type"],
            "scopes": conn.get("scopes") or "",
            "last_verified_at": conn.get("last_verified_at"),
            "token": token,
        }

    # Optional env fallback if user configured GITHUB_TOKEN in .env
    if Config.GITHUB_TOKEN:
        return connect_github_account(db_path, Config.GITHUB_TOKEN, auth_type="env", include_token=True)

    raise WorkflowError(
        "GitHub account is not connected. Please connect your GitHub Personal Access Token first.",
        status_code=401,
    )


def get_github_connection_status(db_path: Optional[str]) -> Dict[str, Any]:
    """Return safe GitHub connection metadata without ever returning the raw token."""
    conn = GitHubConnectionModel.get_active_connection(db_path)
    if not conn and Config.GITHUB_TOKEN:
        try:
            connect_github_account(db_path, Config.GITHUB_TOKEN, auth_type="env")
            conn = GitHubConnectionModel.get_active_connection(db_path)
        except Exception:
            conn = None

    if not conn:
        return {"connected": False}

    return {
        "connected": True,
        "username": conn["username"],
        "display_name": conn.get("display_name") or conn["username"],
        "avatar_url": conn.get("avatar_url") or "",
        "profile_url": conn.get("profile_url") or "",
        "auth_type": conn["auth_type"],
        "token_preview": conn["token_preview"],
        "scopes": conn.get("scopes") or "",
        "last_verified_at": conn.get("last_verified_at"),
    }


def connect_github_account(
    db_path: Optional[str],
    token: str,
    auth_type: str = "pat",
    include_token: bool = False,
) -> Dict[str, Any]:
    """Authenticate against GitHub API, persist encrypted token, and log activity."""
    gh = GitHubService(token)
    user_info = gh.verify_user()

    user = UserModel.upsert_user(
        db_path,
        github_id=user_info["github_id"],
        username=user_info["username"],
        display_name=user_info["display_name"],
        email=user_info["email"],
        avatar_url=user_info["avatar_url"],
        profile_url=user_info["profile_url"],
    )

    cipher = _get_cipher()
    encrypted = cipher.encrypt(token)
    preview = mask_token(token)
    conn = GitHubConnectionModel.save_connection(
        db_path,
        user_id=user["id"],
        auth_type=auth_type,
        encrypted_token=encrypted,
        token_preview=preview,
        scopes=user_info.get("scopes", ""),
    )

    ActivityLogModel.add_log(
        db_path,
        event_type="github_connected",
        message=f"Connected GitHub account @{user['username']} ({auth_type.upper()})",
        level="success",
        user_id=user["id"],
        details={"scopes": user_info.get("scopes", "")},
    )

    result = {
        "connected": True,
        "user_id": user["id"],
        "username": user["username"],
        "display_name": user["display_name"],
        "avatar_url": user["avatar_url"],
        "profile_url": user["profile_url"],
        "auth_type": conn["auth_type"],
        "token_preview": conn["token_preview"],
        "scopes": conn["scopes"],
        "last_verified_at": conn["last_verified_at"],
    }
    if include_token:
        result["token"] = token
    return result


def validate_and_connect_repository(db_path: Optional[str], repo_url: str) -> Dict[str, Any]:
    """Validate GitHub URL, verify access & push permissions, fetch PR counts, and save repo."""
    owner, repo_name, normalized_url = parse_github_repo_url(repo_url)
    creds = get_active_github_credentials(db_path)
    gh = GitHubService(creds["token"])

    repo_meta = gh.get_repository(owner, repo_name)
    pr_counts = gh.get_pr_counts(owner, repo_name)

    payload = {
        **repo_meta,
        **pr_counts,
        "user_id": creds["user_id"],
    }
    saved = RepositoryModel.upsert_repository(db_path, payload)

    ActivityLogModel.add_log(
        db_path,
        event_type="repository_validated",
        message=(
            f"Connected repository {saved['full_name']} "
            f"(default: {saved['default_branch']}, push access: {bool(saved['has_push_access'])})"
        ),
        level="success" if saved["has_push_access"] else "warning",
        user_id=creds["user_id"],
        repository_id=saved["id"],
        details={
            "existing_open_prs": saved["existing_open_prs"],
            "existing_closed_prs": saved["existing_closed_prs"],
        },
    )
    return saved


def analyze_repository_and_propose(
    db_path: Optional[str],
    repo_url: str,
    requested_count: int,
    categories: List[str],
    batch_size: int = 10,
) -> Dict[str, Any]:
    """Clone repository, run static analysis, deduplicate against GitHub PRs, and save proposals."""
    repo_record = validate_and_connect_repository(db_path, repo_url)
    if not repo_record["has_push_access"]:
        raise WorkflowError(
            f"Write (push) permission is required on '{repo_record['full_name']}' to create branches and Pull Requests.",
            status_code=403,
        )

    creds = get_active_github_credentials(db_path)
    gh = GitHubService(creds["token"])
    git_svc = GitService()

    job = GenerationJobModel.create_job(
        db_path,
        user_id=creds["user_id"],
        repository_id=repo_record["id"],
        requested_pr_count=requested_count,
        batch_size=batch_size,
        categories=categories,
        status="analyzing",
    )

    try:
        with _get_repo_lock(repo_record["id"]):
            ActivityLogModel.add_log(
                db_path,
                event_type="repository_analysis_started",
                message=f"Cloning and analyzing {repo_record['full_name']} (target: {requested_count} PRs)",
                level="info",
                user_id=creds["user_id"],
                repository_id=repo_record["id"],
                job_id=job["id"],
            )

            clone_path = git_svc.clone_or_refresh(
                clone_url=repo_record["clone_url"],
                owner=repo_record["owner"],
                repo_name=repo_record["name"],
                default_branch=repo_record["default_branch"],
                token=creds["token"],
            )
            RepositoryModel.mark_analyzed(db_path, repo_record["id"], str(clone_path))

            # Fetch live GitHub PRs for duplicate prevention
            gh_prs = gh.list_existing_pull_requests(repo_record["owner"], repo_record["name"], state="all", max_items=200)
            db_existing = PullRequestModel.get_existing_branches_and_titles(db_path, repo_record["id"])
            existing_hashes = ImprovementProposalModel.get_existing_hashes(db_path, repo_record["id"])

            existing_branches = set(db_existing["branches"])
            existing_titles = set(db_existing["titles"])
            for pr in gh_prs:
                if pr.get("head", {}).get("ref"):
                    existing_branches.add(pr["head"]["ref"])
                if pr.get("title"):
                    existing_titles.add(pr["title"].strip().lower())

            analysis = analyze_repository(
                repo_root=clone_path,
                repository_id=repo_record["id"],
                repo_full_name=repo_record["full_name"],
                categories=categories,
                requested_count=requested_count,
                existing_hashes=existing_hashes,
                existing_branches=existing_branches,
                existing_titles=existing_titles,
            )

        for prop in analysis["proposals"]:
            prop["job_id"] = job["id"]

        saved_proposals = ImprovementProposalModel.bulk_create(db_path, analysis["proposals"])
        found_count = len(saved_proposals)

        job = GenerationJobModel.update_job(
            db_path,
            job["id"],
            available_proposals_count=found_count,
            pending_prs_count=found_count,
            status="ready_for_approval" if found_count > 0 else "completed_partial",
            completed_at=None if found_count > 0 else _utc_now(),
        )

        ActivityLogModel.add_log(
            db_path,
            event_type="repository_analysis_completed",
            message=(
                f"Analyzed {analysis['scanned_files']} files in {repo_record['full_name']}; "
                f"found {found_count} valid non-duplicate improvement opportunities (requested {requested_count})."
            ),
            level="success" if found_count > 0 else "warning",
            user_id=creds["user_id"],
            repository_id=repo_record["id"],
            job_id=job["id"],
        )

        return {
            "job": job,
            "repository": RepositoryModel.get_by_id(db_path, repo_record["id"]),
            "scanned_files": analysis["scanned_files"],
            "detected_languages": analysis["detected_languages"],
            "requested_count": requested_count,
            "valid_proposals_count": found_count,
            "proposals": [_serialize_proposal(p) for p in saved_proposals],
        }

    except Exception as exc:
        safe_msg = redact_secrets(str(exc), [creds["token"]])
        GenerationJobModel.update_job(
            db_path, job["id"], status="failed", error_message=safe_msg
        )
        ActivityLogModel.add_log(
            db_path,
            event_type="repository_analysis_failed",
            message=f"Analysis failed for {repo_record['full_name']}: {safe_msg}",
            level="error",
            user_id=creds["user_id"],
            repository_id=repo_record["id"],
            job_id=job["id"],
        )
        raise


def prepare_generation_batches(
    db_path: Optional[str],
    job_id: int,
    approved_proposal_ids: Optional[List[int]] = None,
    batch_size: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Lock in user-approved proposals and divide them into sequential batches (e.g. 10 PRs each).
    Every batch starts in `awaiting_approval` so the user must explicitly confirm before publishing.
    """
    job = GenerationJobModel.get_job(db_path, job_id)
    if not job:
        raise WorkflowError("Generation job not found.", status_code=404)

    existing_batches = GenerationBatchModel.list_for_job(db_path, job_id)
    if existing_batches:
        return get_job_status_payload(db_path, job_id)

    all_proposals = ImprovementProposalModel.list_for_job(db_path, job_id)
    if not all_proposals:
        raise WorkflowError("No improvement proposals available for this job.", status_code=400)

    if approved_proposal_ids is not None:
        approved_set = set(int(pid) for pid in approved_proposal_ids)
        selected = [p for p in all_proposals if p["id"] in approved_set]
        for p in all_proposals:
            if p["id"] not in approved_set:
                ImprovementProposalModel.update_status(db_path, p["id"], "skipped")
    else:
        selected = all_proposals

    if not selected:
        raise WorkflowError("Please approve at least one improvement proposal to generate PRs.", status_code=400)

    effective_batch_size = batch_size or job["batch_size"] or Config.DEFAULT_BATCH_SIZE
    total_batches = math.ceil(len(selected) / effective_batch_size)

    batches_created: List[Dict[str, Any]] = []
    for idx in range(total_batches):
        chunk = selected[idx * effective_batch_size : (idx + 1) * effective_batch_size]
        batch = GenerationBatchModel.create_batch(
            db_path,
            job_id=job_id,
            batch_number=idx + 1,
            planned_count=len(chunk),
            status="awaiting_approval",
        )
        ImprovementProposalModel.assign_batch(
            db_path, [p["id"] for p in chunk], batch["id"], job_id
        )
        batches_created.append(batch)

    GenerationJobModel.update_job(
        db_path,
        job_id,
        status="awaiting_batch_approval",
        current_batch_number=1,
        total_batches=total_batches,
        pending_prs_count=len(selected),
    )

    ActivityLogModel.add_log(
        db_path,
        event_type="batches_prepared",
        message=(
            f"Prepared {len(selected)} approved proposals into {total_batches} batch(es) "
            f"(up to {effective_batch_size} PRs/batch). Waiting for Batch 1 approval."
        ),
        level="info",
        user_id=job["user_id"],
        repository_id=job["repository_id"],
        job_id=job_id,
    )

    return get_job_status_payload(db_path, job_id)


def approve_and_run_batch(
    db_path: Optional[str],
    batch_id: int,
    run_async: bool = True,
) -> Dict[str, Any]:
    """Approve a batch and execute real Git branch/commit/push + GitHub PR creation."""
    batch = GenerationBatchModel.get_batch(db_path, batch_id)
    if not batch:
        raise WorkflowError("Batch not found.", status_code=404)

    job = GenerationJobModel.get_job(db_path, batch["job_id"])
    if not job:
        raise WorkflowError("Generation job not found.", status_code=404)

    if batch["status"] in ("processing", "completed"):
        raise WorkflowError(f"Batch {batch['batch_number']} is already {batch['status']}.", status_code=409)

    if job["status"] == "cancelled":
        raise WorkflowError("This generation job has been cancelled.", status_code=400)

    # Verify active credentials before starting
    creds = get_active_github_credentials(db_path)

    GenerationBatchModel.update_batch(
        db_path, batch_id, status="processing", approved_at=_utc_now()
    )
    GenerationJobModel.update_job(
        db_path,
        job["id"],
        status="running",
        current_batch_number=batch["batch_number"],
        error_message="",
    )

    ActivityLogModel.add_log(
        db_path,
        event_type="batch_approved",
        message=f"User approved Batch {batch['batch_number']} ({batch['planned_count']} PRs) for {job['repository_full_name']}.",
        level="info",
        user_id=creds["user_id"],
        repository_id=job["repository_id"],
        job_id=job["id"],
    )

    if run_async:
        t = threading.Thread(
            target=_execute_batch_worker,
            args=(db_path, job["id"], batch_id),
            daemon=True,
        )
        with _JOB_LOCK:
            _JOB_THREADS[job["id"]] = t
        t.start()
        return get_job_status_payload(db_path, job["id"])

    _execute_batch_worker(db_path, job["id"], batch_id)
    return get_job_status_payload(db_path, job["id"])


def _execute_batch_worker(db_path: Optional[str], job_id: int, batch_id: int) -> None:
    """Worker executing each approved proposal in a batch against real Git & GitHub API."""
    try:
        creds = get_active_github_credentials(db_path)
    except WorkflowError as exc:
        GenerationBatchModel.update_batch(db_path, batch_id, status="failed", error_message=exc.message)
        GenerationJobModel.update_job(db_path, job_id, status="failed", error_message=exc.message)
        return

    job = GenerationJobModel.get_job(db_path, job_id)
    repo_record = RepositoryModel.get_by_id(db_path, job["repository_id"])
    batch = GenerationBatchModel.get_batch(db_path, batch_id)
    proposals = ImprovementProposalModel.list_for_batch(db_path, batch_id)

    gh = GitHubService(creds["token"])
    git_svc = GitService()
    repo_path = Path(repo_record["local_clone_path"])

    # Ensure clone exists
    if not repo_path.exists():
        repo_path = git_svc.clone_or_refresh(
            repo_record["clone_url"],
            repo_record["owner"],
            repo_record["name"],
            repo_record["default_branch"],
            token=creds["token"],
        )
        RepositoryModel.mark_analyzed(db_path, repo_record["id"], str(repo_path))

    success_count = batch["success_count"]
    failed_count = batch["failed_count"]

    for proposal in proposals:
        # Check pause or cancel signals before each PR
        latest_job = GenerationJobModel.get_job(db_path, job_id)
        if latest_job["status"] in ("paused", "cancelled"):
            GenerationBatchModel.update_batch(
                db_path,
                batch_id,
                status="awaiting_approval" if latest_job["status"] == "paused" else "skipped",
                success_count=success_count,
                failed_count=failed_count,
            )
            return

        if proposal["status"] in ("pr_created", "skipped"):
            continue

        ImprovementProposalModel.update_status(db_path, proposal["id"], "processing")
        patch = json.loads(proposal["patch_payload_json"])

        try:
            # Duplicate check against live DB
            existing_db = PullRequestModel.get_existing_branches_and_titles(db_path, repo_record["id"])
            if proposal["branch_name"] in existing_db["branches"] or proposal["title"].strip().lower() in existing_db["titles"]:
                raise GitOperationError(f"Duplicate PR prevented for '{proposal['title']}'.")

            def _validator(root: Path, target: Path, vtype: str = patch["validation_type"]) -> None:
                validate_proposal_change(root, target, vtype)

            commit_sha = git_svc.create_branch_commit_and_push(
                repo_path=repo_path,
                base_branch=repo_record["default_branch"],
                new_branch=proposal["branch_name"],
                rel_file_path=patch["file_path"],
                new_content=patch["new_content"],
                original_sha256=patch.get("original_sha256"),
                action=patch["action"],
                commit_message=proposal["commit_message"],
                author_name=creds["display_name"],
                author_email=f"{creds['username']}@users.noreply.github.com",
                token=creds["token"],
                validator_fn=_validator,
            )

            pr_body = (
                f"## Summary\n\n{proposal['description']}\n\n"
                f"- **Category:** {proposal['category']}\n"
                f"- **File:** `{proposal['file_path']}`\n"
                f"- **Commit:** `{commit_sha[:8]}`\n\n"
                "_Generated and verified by PRFlow._"
            )

            created_pr = gh.create_pull_request(
                owner=repo_record["owner"],
                repo=repo_record["name"],
                title=proposal["title"],
                head=proposal["branch_name"],
                base=repo_record["default_branch"],
                body=pr_body,
            )

            PullRequestModel.upsert_pull_request(
                db_path,
                {
                    "repository_id": repo_record["id"],
                    "job_id": job_id,
                    "batch_id": batch_id,
                    "proposal_id": proposal["id"],
                    "github_pr_id": created_pr["github_pr_id"],
                    "pr_number": created_pr["pr_number"],
                    "title": created_pr["title"],
                    "body": pr_body,
                    "branch_name": created_pr["branch_name"],
                    "base_branch": created_pr["base_branch"],
                    "commit_sha": commit_sha,
                    "html_url": created_pr["html_url"],
                    "status": created_pr["status"],
                    "category": proposal["category"],
                    "created_by_prflow": True,
                    "github_created_at": created_pr.get("github_created_at"),
                    "merged_at": created_pr.get("merged_at"),
                    "closed_at": created_pr.get("closed_at"),
                },
            )

            ImprovementProposalModel.update_status(db_path, proposal["id"], "pr_created")
            success_count += 1

            latest_job = GenerationJobModel.get_job(db_path, job_id)
            GenerationJobModel.update_job(
                db_path,
                job_id,
                created_prs_count=latest_job["created_prs_count"] + 1,
                pending_prs_count=max(0, latest_job["pending_prs_count"] - 1),
            )
            GenerationBatchModel.update_batch(
                db_path, batch_id, success_count=success_count, failed_count=failed_count
            )

            ActivityLogModel.add_log(
                db_path,
                event_type="pull_request_created",
                message=f"Created PR #{created_pr['pr_number']} in {repo_record['full_name']}: {created_pr['title']}",
                level="success",
                user_id=creds["user_id"],
                repository_id=repo_record["id"],
                job_id=job_id,
                details={"pr_number": created_pr["pr_number"], "html_url": created_pr["html_url"]},
            )
            # Gentle pacing to respect GitHub secondary rate limits
            time.sleep(0.4)

        except GitHubAPIError as exc:
            safe_err = redact_secrets(exc.message, [creds["token"]])
            if exc.is_rate_limit:
                ImprovementProposalModel.update_status(db_path, proposal["id"], "queued", safe_err)
                GenerationBatchModel.update_batch(
                    db_path,
                    batch_id,
                    status="awaiting_approval",
                    success_count=success_count,
                    failed_count=failed_count,
                    error_message=safe_err,
                )
                GenerationJobModel.update_job(
                    db_path, job_id, status="paused", error_message=safe_err
                )
                ActivityLogModel.add_log(
                    db_path,
                    event_type="rate_limit_paused",
                    message=f"Job paused due to GitHub rate limit: {safe_err}",
                    level="warning",
                    user_id=creds["user_id"],
                    repository_id=repo_record["id"],
                    job_id=job_id,
                )
                return

            failed_count += 1
            ImprovementProposalModel.update_status(db_path, proposal["id"], "failed", safe_err)
            latest_job = GenerationJobModel.get_job(db_path, job_id)
            GenerationJobModel.update_job(
                db_path,
                job_id,
                failed_prs_count=latest_job["failed_prs_count"] + 1,
                pending_prs_count=max(0, latest_job["pending_prs_count"] - 1),
            )
            GenerationBatchModel.update_batch(
                db_path, batch_id, success_count=success_count, failed_count=failed_count
            )
            ActivityLogModel.add_log(
                db_path,
                event_type="pull_request_failed",
                message=f"Failed PR '{proposal['title']}': {safe_err}",
                level="error",
                user_id=creds["user_id"],
                repository_id=repo_record["id"],
                job_id=job_id,
            )

        except Exception as exc:
            safe_err = redact_secrets(str(exc), [creds["token"]])
            failed_count += 1
            ImprovementProposalModel.update_status(db_path, proposal["id"], "failed", safe_err)
            latest_job = GenerationJobModel.get_job(db_path, job_id)
            GenerationJobModel.update_job(
                db_path,
                job_id,
                failed_prs_count=latest_job["failed_prs_count"] + 1,
                pending_prs_count=max(0, latest_job["pending_prs_count"] - 1),
            )
            GenerationBatchModel.update_batch(
                db_path, batch_id, success_count=success_count, failed_count=failed_count
            )
            ActivityLogModel.add_log(
                db_path,
                event_type="pull_request_failed",
                message=f"Failed PR '{proposal['title']}': {safe_err}",
                level="error",
                user_id=creds["user_id"],
                repository_id=repo_record["id"],
                job_id=job_id,
            )

    # Finalize batch
    batch_status = "completed" if failed_count == 0 else ("partial" if success_count > 0 else "failed")
    GenerationBatchModel.update_batch(
        db_path,
        batch_id,
        status=batch_status,
        success_count=success_count,
        failed_count=failed_count,
        completed_at=_utc_now(),
    )

    # Check if there is a next batch awaiting approval
    batches = GenerationBatchModel.list_for_job(db_path, job_id)
    next_batches = [b for b in batches if b["batch_number"] > batch["batch_number"] and b["status"] == "awaiting_approval"]
    latest_job = GenerationJobModel.get_job(db_path, job_id)

    if next_batches:
        next_b = next_batches[0]
        GenerationJobModel.update_job(
            db_path,
            job_id,
            status="awaiting_batch_approval",
            current_batch_number=next_b["batch_number"],
        )
        ActivityLogModel.add_log(
            db_path,
            event_type="batch_completed",
            message=f"Batch {batch['batch_number']} finished ({success_count} created, {failed_count} failed). Waiting for Batch {next_b['batch_number']} confirmation.",
            level="info",
            user_id=creds["user_id"],
            repository_id=repo_record["id"],
            job_id=job_id,
        )
    else:
        final_status = (
            "completed"
            if latest_job["failed_prs_count"] == 0
            and latest_job["created_prs_count"] == latest_job["requested_pr_count"]
            else ("failed" if latest_job["created_prs_count"] == 0 else "completed_partial")
        )
        GenerationJobModel.update_job(
            db_path,
            job_id,
            status=final_status,
            pending_prs_count=0,
            completed_at=_utc_now(),
        )
        ActivityLogModel.add_log(
            db_path,
            event_type="job_completed",
            message=f"PR generation job #{job_id} finished: {latest_job['created_prs_count']} PRs created, {latest_job['failed_prs_count']} failed.",
            level="success" if latest_job["created_prs_count"] > 0 else "error",
            user_id=creds["user_id"],
            repository_id=repo_record["id"],
            job_id=job_id,
        )


def pause_job(db_path: Optional[str], job_id: int) -> Dict[str, Any]:
    job = GenerationJobModel.get_job(db_path, job_id)
    if not job:
        raise WorkflowError("Job not found.", status_code=404)
    GenerationJobModel.update_job(db_path, job_id, status="paused")
    ActivityLogModel.add_log(
        db_path,
        event_type="job_paused",
        message=f"Paused generation job #{job_id}.",
        level="warning",
        repository_id=job["repository_id"],
        job_id=job_id,
    )
    return get_job_status_payload(db_path, job_id)


def resume_job(db_path: Optional[str], job_id: int) -> Dict[str, Any]:
    job = GenerationJobModel.get_job(db_path, job_id)
    if not job:
        raise WorkflowError("Job not found.", status_code=404)
    batches = GenerationBatchModel.list_for_job(db_path, job_id)
    pending_batch = next((b for b in batches if b["status"] == "awaiting_approval"), None)
    if not pending_batch:
        raise WorkflowError("No pending batches left to resume.", status_code=400)
    GenerationJobModel.update_job(
        db_path,
        job_id,
        status="awaiting_batch_approval",
        current_batch_number=pending_batch["batch_number"],
        error_message="",
    )
    ActivityLogModel.add_log(
        db_path,
        event_type="job_resumed",
        message=f"Resumed generation job #{job_id}; Batch {pending_batch['batch_number']} ready for confirmation.",
        level="info",
        repository_id=job["repository_id"],
        job_id=job_id,
    )
    return get_job_status_payload(db_path, job_id)


def cancel_job(db_path: Optional[str], job_id: int) -> Dict[str, Any]:
    job = GenerationJobModel.get_job(db_path, job_id)
    if not job:
        raise WorkflowError("Job not found.", status_code=404)
    GenerationJobModel.update_job(
        db_path, job_id, status="cancelled", pending_prs_count=0, completed_at=_utc_now()
    )
    ActivityLogModel.add_log(
        db_path,
        event_type="job_cancelled",
        message=f"Cancelled generation job #{job_id}.",
        level="warning",
        repository_id=job["repository_id"],
        job_id=job_id,
    )
    return get_job_status_payload(db_path, job_id)


def skip_batch(db_path: Optional[str], batch_id: int) -> Dict[str, Any]:
    batch = GenerationBatchModel.get_batch(db_path, batch_id)
    if not batch:
        raise WorkflowError("Batch not found.", status_code=404)
    job = GenerationJobModel.get_job(db_path, batch["job_id"])
    GenerationBatchModel.update_batch(db_path, batch_id, status="skipped", completed_at=_utc_now())
    proposals = ImprovementProposalModel.list_for_batch(db_path, batch_id)
    for p in proposals:
        if p["status"] in ("proposed", "queued"):
            ImprovementProposalModel.update_status(db_path, p["id"], "skipped")

    batches = GenerationBatchModel.list_for_job(db_path, job["id"])
    next_b = next(
        (b for b in batches if b["batch_number"] > batch["batch_number"] and b["status"] == "awaiting_approval"),
        None,
    )
    pending_rem = max(0, job["pending_prs_count"] - len(proposals))
    if next_b:
        GenerationJobModel.update_job(
            db_path,
            job["id"],
            status="awaiting_batch_approval",
            current_batch_number=next_b["batch_number"],
            pending_prs_count=pending_rem,
        )
    else:
        GenerationJobModel.update_job(
            db_path,
            job["id"],
            status="completed_partial" if job["created_prs_count"] > 0 else "cancelled",
            pending_prs_count=0,
            completed_at=_utc_now(),
        )
    return get_job_status_payload(db_path, job["id"])


def sync_pull_requests_with_github(
    db_path: Optional[str], repository_id: Optional[int] = None
) -> Dict[str, Any]:
    """Refresh live open/closed/merged status of tracked PRs and repository counts from GitHub API."""
    creds = get_active_github_credentials(db_path)
    gh = GitHubService(creds["token"])

    repos = (
        [RepositoryModel.get_by_id(db_path, repository_id)]
        if repository_id
        else RepositoryModel.list_all(db_path)
    )
    repos = [r for r in repos if r is not None]

    synced_prs = 0
    for repo in repos:
        try:
            counts = gh.get_pr_counts(repo["owner"], repo["name"])
            meta = gh.get_repository(repo["owner"], repo["name"])
            RepositoryModel.upsert_repository(db_path, {**meta, **counts})

            tracked = PullRequestModel.list_pull_requests(db_path, repository_id=repo["id"], limit=200)
            for pr in tracked:
                try:
                    live = gh.get_pull_request(repo["owner"], repo["name"], pr["pr_number"])
                    PullRequestModel.upsert_pull_request(
                        db_path,
                        {
                            **pr,
                            **live,
                            "repository_id": repo["id"],
                            "created_by_prflow": bool(pr["created_by_prflow"]),
                        },
                    )
                    synced_prs += 1
                except GitHubAPIError:
                    continue
        except GitHubAPIError as exc:
            logger.warning("Failed syncing repo %s: %s", repo["full_name"], exc.message)

    return {"synced_repositories": len(repos), "synced_pull_requests": synced_prs}


def get_job_status_payload(db_path: Optional[str], job_id: int) -> Dict[str, Any]:
    """Return full job status including batches, proposals, and created PRs."""
    job = GenerationJobModel.get_job(db_path, job_id)
    if not job:
        raise WorkflowError("Job not found.", status_code=404)

    batches = GenerationBatchModel.list_for_job(db_path, job_id)
    proposals = ImprovementProposalModel.list_for_job(db_path, job_id)
    created_prs = PullRequestModel.list_pull_requests(db_path, repository_id=job["repository_id"], limit=200)
    job_prs = [pr for pr in created_prs if pr.get("job_id") == job_id]

    total_target = max(1, job["available_proposals_count"] or job["requested_pr_count"])
    processed = job["created_prs_count"] + job["failed_prs_count"]
    progress_pct = round(min(100.0, (processed / total_target) * 100.0), 1)

    return {
        "job": {
            **job,
            "categories": json.loads(job["categories_json"]),
            "progress_percentage": progress_pct,
        },
        "batches": batches,
        "proposals": [_serialize_proposal(p) for p in proposals],
        "pull_requests": job_prs,
    }


def _serialize_proposal(prop: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": prop["id"],
        "job_id": prop["job_id"],
        "repository_id": prop["repository_id"],
        "batch_id": prop["batch_id"],
        "proposal_hash": prop["proposal_hash"],
        "category": prop["category"],
        "title": prop["title"],
        "description": prop["description"],
        "file_path": prop["file_path"],
        "branch_name": prop["branch_name"],
        "commit_message": prop["commit_message"],
        "diff_preview": prop["diff_preview"],
        "is_approved": bool(prop["is_approved"]),
        "status": prop["status"],
        "error_message": prop["error_message"],
        "created_at": prop["created_at"],
    }


def _utc_now() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

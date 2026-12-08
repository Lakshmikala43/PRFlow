"""Tests for SQLite schema, foreign keys, CRUD models, and analytics queries."""

from backend.models.database import db_session
from backend.models.repositories import (
    ActivityLogModel,
    GenerationBatchModel,
    GenerationJobModel,
    GitHubConnectionModel,
    PullRequestModel,
    RepositoryModel,
    UserModel,
)


def test_all_required_tables_exist(temp_db):
    expected_tables = {
        "users",
        "github_connections",
        "repositories",
        "generation_jobs",
        "improvement_proposals",
        "pull_requests",
        "generation_batches",
        "activity_logs",
    }
    with db_session(temp_db) as conn:
        rows = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
        found = {r["name"] for r in rows}
    assert expected_tables.issubset(found)


def test_database_crud_and_analytics_relationships(temp_db):
    user = UserModel.upsert_user(
        temp_db,
        github_id=101,
        username="devuser",
        display_name="Dev User",
    )
    conn_row = GitHubConnectionModel.save_connection(
        temp_db,
        user_id=user["id"],
        auth_type="pat",
        encrypted_token="encrypted-xyz",
        token_preview="ghp_...1234",
        scopes="repo",
    )
    assert conn_row["is_active"] == 1

    repo = RepositoryModel.upsert_repository(
        temp_db,
        {
            "user_id": user["id"],
            "github_repo_id": 555,
            "owner": "devuser",
            "name": "sample-app",
            "full_name": "devuser/sample-app",
            "html_url": "https://github.com/devuser/sample-app",
            "clone_url": "https://github.com/devuser/sample-app.git",
            "default_branch": "main",
            "has_push_access": True,
            "existing_open_prs": 3,
            "existing_closed_prs": 7,
            "existing_total_prs": 10,
        },
    )
    assert repo["full_name"] == "devuser/sample-app"

    job = GenerationJobModel.create_job(
        temp_db,
        user_id=user["id"],
        repository_id=repo["id"],
        requested_pr_count=100,
        batch_size=10,
        categories=["Code Quality"],
    )
    assert job["requested_pr_count"] == 100

    batch = GenerationBatchModel.create_batch(
        temp_db, job_id=job["id"], batch_number=1, planned_count=2, status="completed"
    )
    GenerationBatchModel.update_batch(temp_db, batch["id"], success_count=2, failed_count=0)

    PullRequestModel.upsert_pull_request(
        temp_db,
        {
            "repository_id": repo["id"],
            "job_id": job["id"],
            "batch_id": batch["id"],
            "pr_number": 11,
            "title": "Fix bare except in app.py",
            "branch_name": "prflow/bug-fixes-app-123",
            "base_branch": "main",
            "html_url": "https://github.com/devuser/sample-app/pull/11",
            "status": "open",
            "category": "Bug Fixes",
            "created_by_prflow": True,
        },
    )
    PullRequestModel.upsert_pull_request(
        temp_db,
        {
            "repository_id": repo["id"],
            "job_id": job["id"],
            "batch_id": batch["id"],
            "pr_number": 12,
            "title": "Add module docstring to utils.py",
            "branch_name": "prflow/documentation-utils-456",
            "base_branch": "main",
            "html_url": "https://github.com/devuser/sample-app/pull/12",
            "status": "merged",
            "category": "Documentation",
            "created_by_prflow": True,
        },
    )

    ActivityLogModel.add_log(
        temp_db,
        event_type="pull_request_created",
        message="Created PR #11",
        level="success",
        user_id=user["id"],
        repository_id=repo["id"],
        job_id=job["id"],
    )

    summary = PullRequestModel.get_analytics_summary(temp_db)
    assert summary["connected_repositories"] == 1
    assert summary["prflow_total_prs"] == 2
    assert summary["prflow_open_prs"] == 1
    assert summary["prflow_merged_prs"] == 1
    assert summary["existing_total_prs"] == 10
    assert summary["successful_batches"] == 1
    assert len(ActivityLogModel.list_logs(temp_db)) == 1

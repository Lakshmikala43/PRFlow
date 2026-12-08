"""Data-access layer for PRFlow SQLite tables."""

import json
import sqlite3
from typing import Any, Dict, List, Optional

from backend.models.database import db_session


def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
    return dict(row) if row is not None else None


def _rows_to_list(rows: List[sqlite3.Row]) -> List[Dict[str, Any]]:
    return [dict(r) for r in rows]


class UserModel:
    """CRUD operations for users."""

    @staticmethod
    def upsert_user(
        db_path: Optional[str],
        github_id: int,
        username: str,
        display_name: str = "",
        email: str = "",
        avatar_url: str = "",
        profile_url: str = "",
    ) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            conn.execute(
                """
                INSERT INTO users (github_id, username, display_name, email, avatar_url, profile_url)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(github_id) DO UPDATE SET
                    username = excluded.username,
                    display_name = excluded.display_name,
                    email = excluded.email,
                    avatar_url = excluded.avatar_url,
                    profile_url = excluded.profile_url,
                    updated_at = datetime('now')
                """,
                (github_id, username, display_name, email, avatar_url, profile_url),
            )
            row = conn.execute(
                "SELECT * FROM users WHERE github_id = ?", (github_id,)
            ).fetchone()
            return dict(row)

    @staticmethod
    def get_by_id(db_path: Optional[str], user_id: int) -> Optional[Dict[str, Any]]:
        with db_session(db_path) as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return _row_to_dict(row)


class GitHubConnectionModel:
    """CRUD operations for github_connections."""

    @staticmethod
    def save_connection(
        db_path: Optional[str],
        user_id: int,
        auth_type: str,
        encrypted_token: str,
        token_preview: str,
        scopes: str = "",
    ) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            conn.execute("UPDATE github_connections SET is_active = 0, updated_at = datetime('now')")
            cur = conn.execute(
                """
                INSERT INTO github_connections
                    (user_id, auth_type, encrypted_token, token_preview, scopes, is_active, last_verified_at)
                VALUES (?, ?, ?, ?, ?, 1, datetime('now'))
                """,
                (user_id, auth_type, encrypted_token, token_preview, scopes),
            )
            row = conn.execute(
                "SELECT * FROM github_connections WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    @staticmethod
    def get_active_connection(db_path: Optional[str]) -> Optional[Dict[str, Any]]:
        with db_session(db_path) as conn:
            row = conn.execute(
                """
                SELECT gc.*, u.username, u.display_name, u.avatar_url, u.profile_url, u.github_id
                FROM github_connections gc
                JOIN users u ON u.id = gc.user_id
                WHERE gc.is_active = 1
                ORDER BY gc.id DESC
                LIMIT 1
                """
            ).fetchone()
            return _row_to_dict(row)

    @staticmethod
    def deactivate_all(db_path: Optional[str]) -> None:
        with db_session(db_path) as conn:
            conn.execute("UPDATE github_connections SET is_active = 0, updated_at = datetime('now')")


class RepositoryModel:
    """CRUD operations for repositories."""

    @staticmethod
    def upsert_repository(db_path: Optional[str], data: Dict[str, Any]) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            conn.execute(
                """
                INSERT INTO repositories (
                    user_id, github_repo_id, owner, name, full_name, html_url, clone_url,
                    default_branch, description, language, is_private, has_push_access,
                    existing_open_prs, existing_closed_prs, existing_total_prs,
                    stars_count, forks_count, local_clone_path, last_synced_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(full_name) DO UPDATE SET
                    user_id = COALESCE(excluded.user_id, repositories.user_id),
                    github_repo_id = excluded.github_repo_id,
                    html_url = excluded.html_url,
                    clone_url = excluded.clone_url,
                    default_branch = excluded.default_branch,
                    description = excluded.description,
                    language = excluded.language,
                    is_private = excluded.is_private,
                    has_push_access = excluded.has_push_access,
                    existing_open_prs = excluded.existing_open_prs,
                    existing_closed_prs = excluded.existing_closed_prs,
                    existing_total_prs = excluded.existing_total_prs,
                    stars_count = excluded.stars_count,
                    forks_count = excluded.forks_count,
                    local_clone_path = CASE
                        WHEN excluded.local_clone_path != '' THEN excluded.local_clone_path
                        ELSE repositories.local_clone_path
                    END,
                    last_synced_at = datetime('now'),
                    updated_at = datetime('now')
                """,
                (
                    data.get("user_id"),
                    data.get("github_repo_id"),
                    data["owner"],
                    data["name"],
                    data["full_name"],
                    data["html_url"],
                    data["clone_url"],
                    data["default_branch"],
                    data.get("description", ""),
                    data.get("language", ""),
                    int(bool(data.get("is_private", False))),
                    int(bool(data.get("has_push_access", False))),
                    int(data.get("existing_open_prs", 0)),
                    int(data.get("existing_closed_prs", 0)),
                    int(data.get("existing_total_prs", 0)),
                    int(data.get("stars_count", 0)),
                    int(data.get("forks_count", 0)),
                    data.get("local_clone_path", ""),
                ),
            )
            row = conn.execute(
                "SELECT * FROM repositories WHERE full_name = ?", (data["full_name"],)
            ).fetchone()
            return dict(row)

    @staticmethod
    def get_by_id(db_path: Optional[str], repo_id: int) -> Optional[Dict[str, Any]]:
        with db_session(db_path) as conn:
            row = conn.execute("SELECT * FROM repositories WHERE id = ?", (repo_id,)).fetchone()
            return _row_to_dict(row)

    @staticmethod
    def get_by_full_name(db_path: Optional[str], full_name: str) -> Optional[Dict[str, Any]]:
        with db_session(db_path) as conn:
            row = conn.execute(
                "SELECT * FROM repositories WHERE lower(full_name) = lower(?)", (full_name,)
            ).fetchone()
            return _row_to_dict(row)

    @staticmethod
    def list_all(db_path: Optional[str]) -> List[Dict[str, Any]]:
        with db_session(db_path) as conn:
            rows = conn.execute(
                """
                SELECT r.*,
                    (SELECT COUNT(*) FROM pull_requests pr WHERE pr.repository_id = r.id AND pr.created_by_prflow = 1) AS prflow_prs_count
                FROM repositories r
                ORDER BY r.updated_at DESC
                """
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def mark_analyzed(db_path: Optional[str], repo_id: int, local_clone_path: str) -> None:
        with db_session(db_path) as conn:
            conn.execute(
                """
                UPDATE repositories
                SET local_clone_path = ?, last_analyzed_at = datetime('now'), updated_at = datetime('now')
                WHERE id = ?
                """,
                (local_clone_path, repo_id),
            )


class GenerationJobModel:
    """CRUD operations for generation_jobs."""

    @staticmethod
    def create_job(
        db_path: Optional[str],
        user_id: Optional[int],
        repository_id: int,
        requested_pr_count: int,
        batch_size: int,
        categories: List[str],
        status: str = "analyzing",
    ) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO generation_jobs (
                    user_id, repository_id, requested_pr_count, batch_size,
                    categories_json, status, pending_prs_count
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    repository_id,
                    requested_pr_count,
                    batch_size,
                    json.dumps(categories),
                    status,
                    requested_pr_count,
                ),
            )
            row = conn.execute(
                "SELECT * FROM generation_jobs WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    @staticmethod
    def get_job(db_path: Optional[str], job_id: int) -> Optional[Dict[str, Any]]:
        with db_session(db_path) as conn:
            row = conn.execute(
                """
                SELECT gj.*, r.full_name AS repository_full_name, r.html_url AS repository_url, r.default_branch
                FROM generation_jobs gj
                JOIN repositories r ON r.id = gj.repository_id
                WHERE gj.id = ?
                """,
                (job_id,),
            ).fetchone()
            return _row_to_dict(row)

    @staticmethod
    def list_jobs(db_path: Optional[str], limit: int = 25) -> List[Dict[str, Any]]:
        with db_session(db_path) as conn:
            rows = conn.execute(
                """
                SELECT gj.*, r.full_name AS repository_full_name, r.html_url AS repository_url, r.default_branch
                FROM generation_jobs gj
                JOIN repositories r ON r.id = gj.repository_id
                ORDER BY gj.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def update_job(db_path: Optional[str], job_id: int, **fields: Any) -> Optional[Dict[str, Any]]:
        if not fields:
            return GenerationJobModel.get_job(db_path, job_id)
        allowed = {
            "available_proposals_count",
            "status",
            "current_batch_number",
            "total_batches",
            "created_prs_count",
            "failed_prs_count",
            "pending_prs_count",
            "error_message",
            "completed_at",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return GenerationJobModel.get_job(db_path, job_id)

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [job_id]
        with db_session(db_path) as conn:
            conn.execute(
                f"UPDATE generation_jobs SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
                values,
            )
        return GenerationJobModel.get_job(db_path, job_id)


class GenerationBatchModel:
    """CRUD operations for generation_batches."""

    @staticmethod
    def create_batch(
        db_path: Optional[str],
        job_id: int,
        batch_number: int,
        planned_count: int,
        status: str = "awaiting_approval",
    ) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO generation_batches (job_id, batch_number, planned_count, status)
                VALUES (?, ?, ?, ?)
                """,
                (job_id, batch_number, planned_count, status),
            )
            row = conn.execute(
                "SELECT * FROM generation_batches WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    @staticmethod
    def get_batch(db_path: Optional[str], batch_id: int) -> Optional[Dict[str, Any]]:
        with db_session(db_path) as conn:
            row = conn.execute(
                "SELECT * FROM generation_batches WHERE id = ?", (batch_id,)
            ).fetchone()
            return _row_to_dict(row)

    @staticmethod
    def list_for_job(db_path: Optional[str], job_id: int) -> List[Dict[str, Any]]:
        with db_session(db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM generation_batches WHERE job_id = ? ORDER BY batch_number ASC",
                (job_id,),
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def update_batch(db_path: Optional[str], batch_id: int, **fields: Any) -> Optional[Dict[str, Any]]:
        allowed = {
            "planned_count",
            "success_count",
            "failed_count",
            "status",
            "approved_at",
            "completed_at",
            "error_message",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return GenerationBatchModel.get_batch(db_path, batch_id)
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [batch_id]
        with db_session(db_path) as conn:
            conn.execute(
                f"UPDATE generation_batches SET {set_clause}, updated_at = datetime('now') WHERE id = ?",
                values,
            )
        return GenerationBatchModel.get_batch(db_path, batch_id)


class ImprovementProposalModel:
    """CRUD operations for improvement_proposals."""

    @staticmethod
    def bulk_create(db_path: Optional[str], proposals: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        created: List[Dict[str, Any]] = []
        with db_session(db_path) as conn:
            for item in proposals:
                cur = conn.execute(
                    """
                    INSERT INTO improvement_proposals (
                        job_id, repository_id, batch_id, proposal_hash, category,
                        title, description, file_path, branch_name, commit_message,
                        diff_preview, patch_payload_json, is_approved, status
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.get("job_id"),
                        item["repository_id"],
                        item.get("batch_id"),
                        item["proposal_hash"],
                        item["category"],
                        item["title"],
                        item["description"],
                        item["file_path"],
                        item["branch_name"],
                        item["commit_message"],
                        item["diff_preview"],
                        json.dumps(item["patch_payload"]),
                        int(bool(item.get("is_approved", True))),
                        item.get("status", "proposed"),
                    ),
                )
                row = conn.execute(
                    "SELECT * FROM improvement_proposals WHERE id = ?", (cur.lastrowid,)
                ).fetchone()
                created.append(dict(row))
        return created

    @staticmethod
    def list_for_job(db_path: Optional[str], job_id: int) -> List[Dict[str, Any]]:
        with db_session(db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM improvement_proposals WHERE job_id = ? ORDER BY id ASC",
                (job_id,),
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def list_for_batch(db_path: Optional[str], batch_id: int) -> List[Dict[str, Any]]:
        with db_session(db_path) as conn:
            rows = conn.execute(
                "SELECT * FROM improvement_proposals WHERE batch_id = ? ORDER BY id ASC",
                (batch_id,),
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def get_by_ids(db_path: Optional[str], proposal_ids: List[int]) -> List[Dict[str, Any]]:
        if not proposal_ids:
            return []
        placeholders = ",".join("?" for _ in proposal_ids)
        with db_session(db_path) as conn:
            rows = conn.execute(
                f"SELECT * FROM improvement_proposals WHERE id IN ({placeholders}) ORDER BY id ASC",
                proposal_ids,
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def assign_batch(db_path: Optional[str], proposal_ids: List[int], batch_id: int, job_id: int) -> None:
        if not proposal_ids:
            return
        placeholders = ",".join("?" for _ in proposal_ids)
        with db_session(db_path) as conn:
            conn.execute(
                f"""
                UPDATE improvement_proposals
                SET batch_id = ?, job_id = ?, status = 'queued', is_approved = 1, updated_at = datetime('now')
                WHERE id IN ({placeholders})
                """,
                [batch_id, job_id, *proposal_ids],
            )

    @staticmethod
    def update_status(
        db_path: Optional[str], proposal_id: int, status: str, error_message: str = ""
    ) -> None:
        with db_session(db_path) as conn:
            conn.execute(
                """
                UPDATE improvement_proposals
                SET status = ?, error_message = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (status, error_message, proposal_id),
            )

    @staticmethod
    def get_existing_hashes(db_path: Optional[str], repository_id: int) -> set:
        with db_session(db_path) as conn:
            rows = conn.execute(
                """
                SELECT proposal_hash FROM improvement_proposals
                WHERE repository_id = ? AND status IN ('pr_created', 'processing', 'queued')
                """,
                (repository_id,),
            ).fetchall()
            return {r["proposal_hash"] for r in rows}


class PullRequestModel:
    """CRUD operations for pull_requests."""

    @staticmethod
    def upsert_pull_request(db_path: Optional[str], data: Dict[str, Any]) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            conn.execute(
                """
                INSERT INTO pull_requests (
                    repository_id, job_id, batch_id, proposal_id, github_pr_id,
                    pr_number, title, body, branch_name, base_branch, commit_sha,
                    html_url, status, category, created_by_prflow,
                    github_created_at, merged_at, closed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(repository_id, pr_number) DO UPDATE SET
                    github_pr_id = COALESCE(excluded.github_pr_id, pull_requests.github_pr_id),
                    title = excluded.title,
                    body = excluded.body,
                    status = excluded.status,
                    merged_at = excluded.merged_at,
                    closed_at = excluded.closed_at,
                    updated_at = datetime('now')
                """,
                (
                    data["repository_id"],
                    data.get("job_id"),
                    data.get("batch_id"),
                    data.get("proposal_id"),
                    data.get("github_pr_id"),
                    int(data["pr_number"]),
                    data["title"],
                    data.get("body", ""),
                    data["branch_name"],
                    data["base_branch"],
                    data.get("commit_sha", ""),
                    data["html_url"],
                    data["status"],
                    data.get("category", ""),
                    int(bool(data.get("created_by_prflow", True))),
                    data.get("github_created_at"),
                    data.get("merged_at"),
                    data.get("closed_at"),
                ),
            )
            row = conn.execute(
                "SELECT * FROM pull_requests WHERE repository_id = ? AND pr_number = ?",
                (data["repository_id"], int(data["pr_number"])),
            ).fetchone()
            return dict(row)

    @staticmethod
    def list_pull_requests(
        db_path: Optional[str],
        repository_id: Optional[int] = None,
        status: Optional[str] = None,
        created_by_prflow: Optional[bool] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        clauses = ["1=1"]
        params: List[Any] = []
        if repository_id is not None:
            clauses.append("pr.repository_id = ?")
            params.append(repository_id)
        if status:
            clauses.append("pr.status = ?")
            params.append(status)
        if created_by_prflow is not None:
            clauses.append("pr.created_by_prflow = ?")
            params.append(int(created_by_prflow))

        where_sql = " AND ".join(clauses)
        with db_session(db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT pr.*, r.full_name AS repository_full_name, r.html_url AS repository_url
                FROM pull_requests pr
                JOIN repositories r ON r.id = pr.repository_id
                WHERE {where_sql}
                ORDER BY pr.id DESC
                LIMIT ? OFFSET ?
                """,
                [*params, limit, offset],
            ).fetchall()
            return _rows_to_list(rows)

    @staticmethod
    def get_existing_branches_and_titles(db_path: Optional[str], repository_id: int) -> Dict[str, set]:
        with db_session(db_path) as conn:
            rows = conn.execute(
                "SELECT branch_name, title FROM pull_requests WHERE repository_id = ?",
                (repository_id,),
            ).fetchall()
            return {
                "branches": {r["branch_name"] for r in rows},
                "titles": {r["title"].strip().lower() for r in rows},
            }

    @staticmethod
    def get_analytics_summary(db_path: Optional[str]) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            repo_count = conn.execute("SELECT COUNT(*) AS c FROM repositories").fetchone()["c"]
            prflow_counts = conn.execute(
                """
                SELECT
                    COUNT(*) AS total,
                    SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) AS open_count,
                    SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END) AS closed_count,
                    SUM(CASE WHEN status = 'merged' THEN 1 ELSE 0 END) AS merged_count
                FROM pull_requests
                WHERE created_by_prflow = 1
                """
            ).fetchone()
            existing_counts = conn.execute(
                """
                SELECT
                    COALESCE(SUM(existing_open_prs), 0) AS existing_open,
                    COALESCE(SUM(existing_closed_prs), 0) AS existing_closed,
                    COALESCE(SUM(existing_total_prs), 0) AS existing_total
                FROM repositories
                """
            ).fetchone()
            failed_attempts = conn.execute(
                "SELECT COALESCE(SUM(failed_prs_count), 0) AS c FROM generation_jobs"
            ).fetchone()["c"]
            batch_counts = conn.execute(
                """
                SELECT
                    SUM(CASE WHEN status IN ('completed', 'partial') AND success_count > 0 THEN 1 ELSE 0 END) AS successful_batches,
                    SUM(CASE WHEN status = 'failed' OR (status = 'partial' AND failed_count > 0 AND success_count = 0) THEN 1 ELSE 0 END) AS failed_batches
                FROM generation_batches
                """
            ).fetchone()
            category_breakdown = conn.execute(
                """
                SELECT COALESCE(NULLIF(category, ''), 'Uncategorized') AS category, COUNT(*) AS count
                FROM pull_requests
                WHERE created_by_prflow = 1
                GROUP BY COALESCE(NULLIF(category, ''), 'Uncategorized')
                ORDER BY count DESC
                """
            ).fetchall()
            repo_activity = conn.execute(
                """
                SELECT
                    r.id, r.full_name, r.default_branch, r.existing_open_prs,
                    r.existing_closed_prs, r.existing_total_prs,
                    COUNT(pr.id) AS prflow_total,
                    SUM(CASE WHEN pr.status = 'open' THEN 1 ELSE 0 END) AS prflow_open,
                    SUM(CASE WHEN pr.status = 'closed' THEN 1 ELSE 0 END) AS prflow_closed,
                    SUM(CASE WHEN pr.status = 'merged' THEN 1 ELSE 0 END) AS prflow_merged
                FROM repositories r
                LEFT JOIN pull_requests pr ON pr.repository_id = r.id AND pr.created_by_prflow = 1
                GROUP BY r.id
                ORDER BY r.updated_at DESC
                """
            ).fetchall()

            return {
                "connected_repositories": repo_count,
                "prflow_total_prs": prflow_counts["total"] or 0,
                "prflow_open_prs": prflow_counts["open_count"] or 0,
                "prflow_closed_prs": prflow_counts["closed_count"] or 0,
                "prflow_merged_prs": prflow_counts["merged_count"] or 0,
                "failed_pr_attempts": failed_attempts or 0,
                "existing_open_prs": existing_counts["existing_open"] or 0,
                "existing_closed_prs": existing_counts["existing_closed"] or 0,
                "existing_total_prs": existing_counts["existing_total"] or 0,
                "successful_batches": batch_counts["successful_batches"] or 0,
                "failed_batches": batch_counts["failed_batches"] or 0,
                "category_breakdown": _rows_to_list(category_breakdown),
                "repository_activity": _rows_to_list(repo_activity),
            }


class ActivityLogModel:
    """CRUD operations for activity_logs."""

    @staticmethod
    def add_log(
        db_path: Optional[str],
        event_type: str,
        message: str,
        level: str = "info",
        user_id: Optional[int] = None,
        repository_id: Optional[int] = None,
        job_id: Optional[int] = None,
        details: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with db_session(db_path) as conn:
            cur = conn.execute(
                """
                INSERT INTO activity_logs (user_id, repository_id, job_id, level, event_type, message, details_json)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    repository_id,
                    job_id,
                    level,
                    event_type,
                    message,
                    json.dumps(details or {}),
                ),
            )
            row = conn.execute(
                "SELECT * FROM activity_logs WHERE id = ?", (cur.lastrowid,)
            ).fetchone()
            return dict(row)

    @staticmethod
    def list_logs(
        db_path: Optional[str],
        level: Optional[str] = None,
        repository_id: Optional[int] = None,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses = ["1=1"]
        params: List[Any] = []
        if level:
            clauses.append("al.level = ?")
            params.append(level)
        if repository_id is not None:
            clauses.append("al.repository_id = ?")
            params.append(repository_id)
        where_sql = " AND ".join(clauses)
        with db_session(db_path) as conn:
            rows = conn.execute(
                f"""
                SELECT al.*, r.full_name AS repository_full_name
                FROM activity_logs al
                LEFT JOIN repositories r ON r.id = al.repository_id
                WHERE {where_sql}
                ORDER BY al.id DESC
                LIMIT ?
                """,
                [*params, limit],
            ).fetchall()
            return _rows_to_list(rows)

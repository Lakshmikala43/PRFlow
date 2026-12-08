"""SQLite database initialization and connection helpers for PRFlow."""

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from backend.app.config import Config

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    github_id INTEGER UNIQUE,
    username TEXT NOT NULL UNIQUE,
    display_name TEXT,
    email TEXT,
    avatar_url TEXT,
    profile_url TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS github_connections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    auth_type TEXT NOT NULL DEFAULT 'pat',
    encrypted_token TEXT NOT NULL,
    token_preview TEXT NOT NULL,
    scopes TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    last_verified_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS repositories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    github_repo_id INTEGER,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    full_name TEXT NOT NULL UNIQUE,
    html_url TEXT NOT NULL,
    clone_url TEXT NOT NULL,
    default_branch TEXT NOT NULL,
    description TEXT DEFAULT '',
    language TEXT DEFAULT '',
    is_private INTEGER NOT NULL DEFAULT 0,
    has_push_access INTEGER NOT NULL DEFAULT 0,
    existing_open_prs INTEGER NOT NULL DEFAULT 0,
    existing_closed_prs INTEGER NOT NULL DEFAULT 0,
    existing_total_prs INTEGER NOT NULL DEFAULT 0,
    stars_count INTEGER NOT NULL DEFAULT 0,
    forks_count INTEGER NOT NULL DEFAULT 0,
    local_clone_path TEXT DEFAULT '',
    last_analyzed_at TEXT,
    last_synced_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS generation_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    repository_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    requested_pr_count INTEGER NOT NULL DEFAULT 100,
    available_proposals_count INTEGER NOT NULL DEFAULT 0,
    batch_size INTEGER NOT NULL DEFAULT 10,
    categories_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    current_batch_number INTEGER NOT NULL DEFAULT 0,
    total_batches INTEGER NOT NULL DEFAULT 0,
    created_prs_count INTEGER NOT NULL DEFAULT 0,
    failed_prs_count INTEGER NOT NULL DEFAULT 0,
    pending_prs_count INTEGER NOT NULL DEFAULT 0,
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS generation_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER NOT NULL REFERENCES generation_jobs(id) ON DELETE CASCADE,
    batch_number INTEGER NOT NULL,
    planned_count INTEGER NOT NULL DEFAULT 0,
    success_count INTEGER NOT NULL DEFAULT 0,
    failed_count INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'awaiting_approval',
    approved_at TEXT,
    completed_at TEXT,
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(job_id, batch_number)
);

CREATE TABLE IF NOT EXISTS improvement_proposals (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id INTEGER REFERENCES generation_jobs(id) ON DELETE CASCADE,
    repository_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    batch_id INTEGER REFERENCES generation_batches(id) ON DELETE SET NULL,
    proposal_hash TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    file_path TEXT NOT NULL,
    branch_name TEXT NOT NULL,
    commit_message TEXT NOT NULL,
    diff_preview TEXT NOT NULL,
    patch_payload_json TEXT NOT NULL,
    is_approved INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'proposed',
    error_message TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS pull_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repository_id INTEGER NOT NULL REFERENCES repositories(id) ON DELETE CASCADE,
    job_id INTEGER REFERENCES generation_jobs(id) ON DELETE SET NULL,
    batch_id INTEGER REFERENCES generation_batches(id) ON DELETE SET NULL,
    proposal_id INTEGER REFERENCES improvement_proposals(id) ON DELETE SET NULL,
    github_pr_id INTEGER,
    pr_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    body TEXT DEFAULT '',
    branch_name TEXT NOT NULL,
    base_branch TEXT NOT NULL,
    commit_sha TEXT DEFAULT '',
    html_url TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    category TEXT DEFAULT '',
    created_by_prflow INTEGER NOT NULL DEFAULT 1,
    github_created_at TEXT,
    merged_at TEXT,
    closed_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(repository_id, pr_number)
);

CREATE TABLE IF NOT EXISTS activity_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    repository_id INTEGER REFERENCES repositories(id) ON DELETE SET NULL,
    job_id INTEGER REFERENCES generation_jobs(id) ON DELETE SET NULL,
    level TEXT NOT NULL DEFAULT 'info',
    event_type TEXT NOT NULL,
    message TEXT NOT NULL,
    details_json TEXT DEFAULT '{}',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_repos_full_name ON repositories(full_name);
CREATE INDEX IF NOT EXISTS idx_jobs_repo_status ON generation_jobs(repository_id, status);
CREATE INDEX IF NOT EXISTS idx_proposals_job_batch ON improvement_proposals(job_id, batch_id, status);
CREATE INDEX IF NOT EXISTS idx_proposals_hash ON improvement_proposals(repository_id, proposal_hash);
CREATE INDEX IF NOT EXISTS idx_prs_repo_status ON pull_requests(repository_id, status);
CREATE INDEX IF NOT EXISTS idx_logs_created_at ON activity_logs(created_at DESC);
"""


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Create a SQLite connection with row factory and foreign keys enabled."""
    target = Path(db_path or Config.DATABASE_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: Optional[str] = None) -> Iterator[sqlite3.Connection]:
    """Context manager that commits on success and rolls back on exception."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Optional[str] = None) -> None:
    """Initialize all PRFlow SQLite tables and indexes."""
    with db_session(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

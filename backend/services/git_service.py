"""Secure GitPython operations for cloning, branching, validating, committing, and pushing."""

import base64
import hashlib
import os
import shutil
import stat
from pathlib import Path
from typing import Callable, Dict, Optional

from git import Actor, GitCommandError, InvalidGitRepositoryError, Repo

from backend.app.config import Config
from backend.utils.logger import get_logger
from backend.utils.security import redact_secrets, sanitize_branch_name

logger = get_logger("prflow.git")


class GitOperationError(Exception):
    """Raised when a Git clone, checkout, commit, or push operation fails."""


def _handle_remove_readonly(func, path, exc_info):
    """Windows helper to clear read-only flags on .git pack/index files during cleanup."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _build_git_auth_env(token: Optional[str]) -> Dict[str, str]:
    """
    Build a subprocess environment passing GitHub credentials via GIT_CONFIG_COUNT
    so the token is never embedded in remote URLs, .git/config, or command arguments.
    """
    env: Dict[str, str] = {"GIT_TERMINAL_PROMPT": "0"}
    if token:
        basic_raw = f"x-access-token:{token}".encode("utf-8")
        encoded = base64.b64encode(basic_raw).decode("ascii")
        env["GIT_CONFIG_COUNT"] = "1"
        env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
        env["GIT_CONFIG_VALUE_0"] = f"AUTHORIZATION: basic {encoded}"
    return env


class GitService:
    """Manages local clones, isolated PR branches, commits, and pushes."""

    def __init__(self, clone_root: Optional[str] = None):
        self.clone_root = Path(clone_root or Config.REPO_CLONE_DIR).resolve()
        self.clone_root.mkdir(parents=True, exist_ok=True)

    def get_repo_dir(self, owner: str, repo_name: str) -> Path:
        safe_owner = "".join(c for c in owner if c.isalnum() or c in "-_")
        safe_name = "".join(c for c in repo_name if c.isalnum() or c in "-_.")
        target = (self.clone_root / f"{safe_owner}__{safe_name}").resolve()
        target.relative_to(self.clone_root)
        return target

    def clone_or_refresh(
        self,
        clone_url: str,
        owner: str,
        repo_name: str,
        default_branch: str,
        token: Optional[str] = None,
    ) -> Path:
        """Clone repository or fetch latest default branch cleanly."""
        repo_dir = self.get_repo_dir(owner, repo_name)
        git_env = _build_git_auth_env(token)

        if repo_dir.exists():
            try:
                repo = Repo(repo_dir)
                if repo.remotes:
                    origin = repo.remotes.origin
                    with repo.git.custom_environment(**git_env):
                        origin.fetch(prune=True)
                    self._reset_to_branch(repo, default_branch)
                    return repo_dir
            except (InvalidGitRepositoryError, GitCommandError) as exc:
                logger.warning("Existing clone invalid or stale, re-cloning: %s", redact_secrets(str(exc), [token or ""]))
                shutil.rmtree(repo_dir, onerror=_handle_remove_readonly)

        try:
            Repo.clone_from(
                clone_url,
                str(repo_dir),
                branch=default_branch,
                env=git_env,
            )
            return repo_dir
        except GitCommandError as exc:
            safe_err = redact_secrets(str(exc), [token or ""])
            raise GitOperationError(f"Failed to clone repository: {safe_err}") from exc

    @staticmethod
    def _reset_to_branch(repo: Repo, branch_name: str) -> None:
        """Reset working tree cleanly to the target branch without force-pushing."""
        repo.git.clean("-fd")
        if f"origin/{branch_name}" in [ref.name for ref in repo.refs]:
            repo.git.checkout("-B", branch_name, f"origin/{branch_name}")
            repo.git.reset("--hard", f"origin/{branch_name}")
        else:
            repo.git.checkout(branch_name)
            repo.git.reset("--hard", branch_name)
        repo.git.clean("-fd")

    def create_branch_commit_and_push(
        self,
        repo_path: Path,
        base_branch: str,
        new_branch: str,
        rel_file_path: str,
        new_content: str,
        original_sha256: Optional[str],
        action: str,
        commit_message: str,
        author_name: str,
        author_email: str,
        token: Optional[str] = None,
        validator_fn: Optional[Callable[[Path, Path], None]] = None,
    ) -> str:
        """
        Create an isolated branch from base_branch, apply file change, validate,
        commit non-empty diff, and push branch to origin (never force-pushing).
        """
        safe_branch = sanitize_branch_name(new_branch)
        if safe_branch == base_branch:
            raise GitOperationError("Refusing to commit directly to the default branch.")

        repo = Repo(repo_path)
        git_env = _build_git_auth_env(token)

        # Ensure latest base branch state
        try:
            if repo.remotes:
                with repo.git.custom_environment(**git_env):
                    repo.remotes.origin.fetch(base_branch)
            self._reset_to_branch(repo, base_branch)
        except GitCommandError as exc:
            raise GitOperationError(
                f"Failed to prepare base branch {base_branch}: {redact_secrets(str(exc), [token or ''])}"
            ) from exc

        # Check branch conflict locally or remotely
        existing_local = {h.name for h in repo.heads}
        if safe_branch in existing_local:
            repo.delete_head(safe_branch, force=True)

        if repo.remotes:
            remote_refs = {ref.remote_head for ref in repo.remotes.origin.refs if hasattr(ref, "remote_head")}
            if safe_branch in remote_refs:
                raise GitOperationError(f"Branch '{safe_branch}' already exists on remote origin.")

        # Resolve target path safely inside repo_path
        repo_root = Path(repo_path).resolve()
        target_file = (repo_root / rel_file_path).resolve()
        try:
            target_file.relative_to(repo_root)
        except ValueError as exc:
            raise GitOperationError(f"Unsafe file path outside repository: {rel_file_path}") from exc

        # Create and switch to new branch
        new_head = repo.create_head(safe_branch)
        new_head.checkout()

        try:
            if action == "create_file":
                if target_file.exists():
                    raise GitOperationError(f"Target file already exists: {rel_file_path}")
                target_file.parent.mkdir(parents=True, exist_ok=True)
                target_file.write_text(new_content, encoding="utf-8", newline="\n")
            else:
                if not target_file.exists():
                    raise GitOperationError(f"Target file not found: {rel_file_path}")
                raw_old_bytes = target_file.read_bytes()
                if original_sha256:
                    normalized_old = raw_old_bytes.decode("utf-8", errors="replace").replace("\r\n", "\n").encode("utf-8")
                    current_hash = hashlib.sha256(normalized_old).hexdigest()
                    if current_hash != original_sha256:
                        raise GitOperationError(
                            f"File '{rel_file_path}' changed upstream since analysis."
                        )
                # Preserve existing line-ending style (CRLF vs LF) to avoid noisy EOL-only diffs
                normalized_new = new_content.replace("\r\n", "\n")
                if b"\r\n" in raw_old_bytes:
                    out_bytes = normalized_new.replace("\n", "\r\n").encode("utf-8")
                else:
                    out_bytes = normalized_new.encode("utf-8")
                if out_bytes == raw_old_bytes:
                    raise GitOperationError(
                        f"No changes detected for '{rel_file_path}'; skipping empty PR."
                    )
                target_file.write_bytes(out_bytes)

            # Run code/test validation before committing
            if validator_fn is not None:
                validator_fn(repo_root, target_file)

            # Prevent empty commits/PRs
            if not repo.is_dirty(untracked_files=True):
                raise GitOperationError(f"No changes detected for '{rel_file_path}'; skipping empty PR.")

            posix_rel = Path(rel_file_path).as_posix()
            repo.index.add([posix_rel])

            # Verify staged tree actually differs from base HEAD (prevents empty commits/PRs)
            if not repo.index.diff("HEAD"):
                raise GitOperationError(f"No changes detected for '{rel_file_path}'; skipping empty PR.")

            actor = Actor(author_name or "PRFlow Bot", author_email or "prflow@users.noreply.github.com")
            commit = repo.index.commit(commit_message, author=actor, committer=actor)

            if repo.remotes:
                with repo.git.custom_environment(**git_env):
                    push_infos = repo.remotes.origin.push(refspec=f"{safe_branch}:{safe_branch}")
                    for info in push_infos:
                        if info.flags & info.ERROR or info.flags & info.REJECTED:
                            raise GitOperationError(f"Remote push rejected: {info.summary}")

            return commit.hexsha
        except GitCommandError as exc:
            safe_err = redact_secrets(str(exc), [token or ""])
            raise GitOperationError(f"Git operation failed: {safe_err}") from exc
        finally:
            # Always restore working tree to base branch
            try:
                self._reset_to_branch(repo, base_branch)
            except Exception:
                pass

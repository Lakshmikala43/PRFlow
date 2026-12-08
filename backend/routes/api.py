"""REST API Blueprint for PRFlow."""

from flask import Blueprint, current_app, jsonify, request

from backend.app.config import Config
from backend.models.repositories import (
    ActivityLogModel,
    GenerationJobModel,
    GitHubConnectionModel,
    ImprovementProposalModel,
    PullRequestModel,
    RepositoryModel,
)
from backend.services.git_service import GitOperationError
from backend.services.github_service import GitHubAPIError
from backend.services.pr_workflow_service import (
    WorkflowError,
    analyze_repository_and_propose,
    approve_and_run_batch,
    cancel_job,
    connect_github_account,
    get_github_connection_status,
    get_job_status_payload,
    pause_job,
    prepare_generation_batches,
    resume_job,
    skip_batch,
    sync_pull_requests_with_github,
    validate_and_connect_repository,
)
from backend.utils.security import parse_github_repo_url
from backend.utils.validators import (
    ALLOWED_CATEGORIES,
    validate_batch_size,
    validate_categories,
    validate_github_token,
    validate_pagination,
    validate_pr_count,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _db_path() -> str:
    return current_app.config["DATABASE_PATH"]


def _json_error(message: str, status_code: int = 400):
    return jsonify({"error": message, "status": status_code}), status_code


@api_bp.route("/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok", "service": "PRFlow Backend"}), 200


@api_bp.route("/github/status", methods=["GET"])
def github_status():
    return jsonify(get_github_connection_status(_db_path())), 200


@api_bp.route("/github/connect", methods=["POST"])
def github_connect():
    data = request.get_json(silent=True) or {}
    try:
        token = validate_github_token(data.get("token"))
        auth_type = data.get("auth_type", "pat")
        if auth_type not in ("pat", "oauth"):
            auth_type = "pat"
        result = connect_github_account(_db_path(), token, auth_type=auth_type)
        return jsonify(result), 200
    except ValueError as exc:
        return _json_error(str(exc), 400)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/github/disconnect", methods=["POST"])
def github_disconnect():
    GitHubConnectionModel.deactivate_all(_db_path())
    ActivityLogModel.add_log(
        _db_path(),
        event_type="github_disconnected",
        message="Disconnected active GitHub account.",
        level="info",
    )
    return jsonify({"connected": False}), 200


@api_bp.route("/repository/validate", methods=["POST"])
def validate_repository():
    data = request.get_json(silent=True) or {}
    raw_url = data.get("repository_url") or data.get("url") or ""
    try:
        saved = validate_and_connect_repository(_db_path(), raw_url)
        return jsonify({"valid": True, "repository": saved}), 200
    except ValueError as exc:
        return _json_error(str(exc), 400)
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/repository/details", methods=["GET"])
def repository_details():
    repo_id = request.args.get("repository_id")
    repo_url = request.args.get("repository_url") or request.args.get("url")
    try:
        if repo_id:
            repo = RepositoryModel.get_by_id(_db_path(), int(repo_id))
            if not repo:
                return _json_error("Repository not found.", 404)
            return jsonify({"repository": repo}), 200
        if repo_url:
            owner, name, _ = parse_github_repo_url(repo_url)
            repo = RepositoryModel.get_by_full_name(_db_path(), f"{owner}/{name}")
            if not repo:
                repo = validate_and_connect_repository(_db_path(), repo_url)
            return jsonify({"repository": repo}), 200
        repos = RepositoryModel.list_all(_db_path())
        return jsonify({"repositories": repos}), 200
    except ValueError as exc:
        return _json_error(str(exc), 400)
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/repositories", methods=["GET"])
def list_repositories():
    repos = RepositoryModel.list_all(_db_path())
    return jsonify({"repositories": repos}), 200


@api_bp.route("/repository/analyze", methods=["POST"])
def analyze_repo():
    data = request.get_json(silent=True) or {}
    raw_url = data.get("repository_url") or data.get("url") or ""
    try:
        requested_count = validate_pr_count(
            data.get("pr_count"),
            default=Config.DEFAULT_PR_COUNT,
            max_count=Config.MAX_PR_COUNT,
        )
        batch_size = validate_batch_size(data.get("batch_size"), default=Config.DEFAULT_BATCH_SIZE)
        categories = validate_categories(data.get("categories") or ALLOWED_CATEGORIES)

        result = analyze_repository_and_propose(
            _db_path(),
            repo_url=raw_url,
            requested_count=requested_count,
            categories=categories,
            batch_size=batch_size,
        )
        return jsonify(result), 200
    except ValueError as exc:
        return _json_error(str(exc), 400)
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitOperationError as exc:
        return _json_error(str(exc), 500)
    except Exception as exc:
        return _json_error(f"Repository analysis failed: {exc}", 500)


@api_bp.route("/improvements/preview", methods=["POST"])
def preview_improvements():
    data = request.get_json(silent=True) or {}
    job_id = data.get("job_id")
    if job_id:
        try:
            payload = get_job_status_payload(_db_path(), int(job_id))
            return jsonify(payload), 200
        except (ValueError, WorkflowError) as exc:
            msg = exc.message if isinstance(exc, WorkflowError) else str(exc)
            code = exc.status_code if isinstance(exc, WorkflowError) else 400
            return _json_error(msg, code)

    # Otherwise run analysis on the provided repo URL and return preview proposals
    return analyze_repo()


@api_bp.route("/pull-requests/generate", methods=["POST"])
def generate_pull_requests():
    data = request.get_json(silent=True) or {}
    try:
        job_id = data.get("job_id")
        batch_size = validate_batch_size(data.get("batch_size"), default=Config.DEFAULT_BATCH_SIZE)

        if not job_id:
            # Allow direct analyze + prepare if user clicked Generate immediately
            raw_url = data.get("repository_url") or data.get("url") or ""
            requested_count = validate_pr_count(
                data.get("pr_count"),
                default=Config.DEFAULT_PR_COUNT,
                max_count=Config.MAX_PR_COUNT,
            )
            categories = validate_categories(data.get("categories") or ALLOWED_CATEGORIES)
            analyzed = analyze_repository_and_propose(
                _db_path(),
                repo_url=raw_url,
                requested_count=requested_count,
                categories=categories,
                batch_size=batch_size,
            )
            job_id = analyzed["job"]["id"]
            if analyzed["valid_proposals_count"] == 0:
                return jsonify(get_job_status_payload(_db_path(), job_id)), 200

        approved_ids = data.get("approved_proposal_ids")
        if approved_ids is not None and not isinstance(approved_ids, list):
            return _json_error("approved_proposal_ids must be a list of integers.", 400)

        payload = prepare_generation_batches(
            _db_path(),
            job_id=int(job_id),
            approved_proposal_ids=approved_ids,
            batch_size=batch_size,
        )
        return jsonify(payload), 200
    except ValueError as exc:
        return _json_error(str(exc), 400)
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitOperationError as exc:
        return _json_error(str(exc), 500)
    except Exception as exc:
        return _json_error(f"Pull request generation failed: {exc}", 500)


@api_bp.route("/pull-requests/batches/<int:batch_id>/approve", methods=["POST"])
def approve_batch(batch_id: int):
    data = request.get_json(silent=True) or {}
    run_async = bool(data.get("async", True))
    try:
        payload = approve_and_run_batch(_db_path(), batch_id, run_async=run_async)
        return jsonify(payload), 200
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/pull-requests/batches/<int:batch_id>/skip", methods=["POST"])
def skip_generation_batch(batch_id: int):
    try:
        payload = skip_batch(_db_path(), batch_id)
        return jsonify(payload), 200
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/pull-requests/jobs/<int:job_id>/pause", methods=["POST"])
def pause_generation_job(job_id: int):
    try:
        return jsonify(pause_job(_db_path(), job_id)), 200
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/pull-requests/jobs/<int:job_id>/resume", methods=["POST"])
def resume_generation_job(job_id: int):
    try:
        return jsonify(resume_job(_db_path(), job_id)), 200
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/pull-requests/jobs/<int:job_id>/cancel", methods=["POST"])
def cancel_generation_job(job_id: int):
    try:
        return jsonify(cancel_job(_db_path(), job_id)), 200
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/pull-requests/status", methods=["GET"])
def pull_request_status():
    job_id = request.args.get("job_id")
    try:
        if job_id:
            return jsonify(get_job_status_payload(_db_path(), int(job_id))), 200
        jobs = GenerationJobModel.list_jobs(_db_path(), limit=20)
        return jsonify({"jobs": jobs}), 200
    except ValueError:
        return _json_error("Invalid job_id parameter.", 400)
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/pull-requests", methods=["GET"])
def list_pull_requests():
    try:
        repo_id = request.args.get("repository_id")
        status = request.args.get("status")
        created_by_prflow = request.args.get("created_by_prflow")
        page, per_page = validate_pagination(
            request.args.get("page"), request.args.get("per_page")
        )
        offset = (page - 1) * per_page

        prflow_filter = None
        if created_by_prflow in ("true", "1"):
            prflow_filter = True
        elif created_by_prflow in ("false", "0"):
            prflow_filter = False

        prs = PullRequestModel.list_pull_requests(
            _db_path(),
            repository_id=int(repo_id) if repo_id else None,
            status=status or None,
            created_by_prflow=prflow_filter,
            limit=per_page,
            offset=offset,
        )
        return jsonify({"pull_requests": prs, "page": page, "per_page": per_page}), 200
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.route("/pull-requests/sync", methods=["POST"])
def sync_pull_requests():
    data = request.get_json(silent=True) or {}
    repo_id = data.get("repository_id")
    try:
        result = sync_pull_requests_with_github(
            _db_path(), repository_id=int(repo_id) if repo_id else None
        )
        return jsonify(result), 200
    except WorkflowError as exc:
        return _json_error(exc.message, exc.status_code)
    except GitHubAPIError as exc:
        return _json_error(exc.message, exc.status_code)


@api_bp.route("/dashboard/analytics", methods=["GET"])
def dashboard_analytics():
    sync = request.args.get("sync") in ("1", "true")
    if sync:
        try:
            sync_pull_requests_with_github(_db_path())
        except Exception:
            pass

    summary = PullRequestModel.get_analytics_summary(_db_path())
    recent_jobs = GenerationJobModel.list_jobs(_db_path(), limit=10)
    recent_prs = PullRequestModel.list_pull_requests(_db_path(), limit=8)
    recent_logs = ActivityLogModel.list_logs(_db_path(), limit=8)
    return jsonify(
        {
            "summary": summary,
            "generation_history": recent_jobs,
            "recent_pull_requests": recent_prs,
            "recent_activity": recent_logs,
        }
    ), 200


@api_bp.route("/activity-logs", methods=["GET"])
def activity_logs():
    level = request.args.get("level")
    repo_id = request.args.get("repository_id")
    try:
        limit = min(500, max(1, int(request.args.get("limit", 100))))
        logs = ActivityLogModel.list_logs(
            _db_path(),
            level=level or None,
            repository_id=int(repo_id) if repo_id else None,
            limit=limit,
        )
        return jsonify({"logs": logs}), 200
    except ValueError:
        return _json_error("Invalid query parameters.", 400)

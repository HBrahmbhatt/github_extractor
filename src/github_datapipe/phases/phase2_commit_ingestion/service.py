"""
Phase 2: Commit Ingestion Service.

This service reads a list of repositories (usually from Phase 1), and for each one,
fetches its commit history from the GitHub API and saves it in JSONL format.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from github_datapipe.core.config import GithubConfig
from github_datapipe.core.github_api import GithubApiClient, GithubApiError
from github_datapipe.core.io import append_jsonl, read_json, read_jsonl, write_json, write_jsonl
from github_datapipe.core.runtime import require_github_token, utc_now


@dataclass(frozen=True)
class FetchCommitsOptions:
    """Options for the commit ingestion phase."""
    output_root: Path = Path(GithubConfig.default_output_root)
    run_id: str | None = None
    repos_file: Path | None = None
    mode: str = "refresh"
    per_page: int = GithubConfig.default_per_page
    max_pages_per_repo: int = GithubConfig.default_max_pages_per_repo
    retry_count: int = GithubConfig.default_retry_count


def fetch_commits(options: FetchCommitsOptions) -> dict[str, Any]:
    """
    Execute Phase 2: Fetch commit history for multiple repositories.

    Iterates through repositories, downloads commits, handles errors and retries,
    and updates the run manifest and status records.

    Args:
        options: Configuration options for ingestion.

    Returns:
        A dictionary containing processing statistics and file paths.
    """
    token = require_github_token()
    if options.max_pages_per_repo <= 0:
        raise ValueError("`max_pages_per_repo` must be greater than 0.")
    if options.per_page <= 0:
        raise ValueError("`per_page` must be greater than 0.")

    output_root = options.output_root.resolve()
    repos_path, run_id = resolve_repo_input(options, output_root)

    run_root = output_root / run_id
    phase_root = run_root / "phase2_commit_ingestion"
    commits_root = phase_root / "commits"
    commits_path = commits_root / "commits-0001.jsonl"
    status_path = phase_root / "repo_status.jsonl"
    manifest_path = phase_root / "manifest.json"

    repos = read_jsonl(repos_path)
    if not repos:
        raise ValueError(f"No repositories found in {repos_path}.")

    prior_statuses = load_status_index(status_path) if options.mode == "resume" else {}

    if options.mode == "refresh" and commits_path.exists():
        commits_path.unlink()
    status_rows: list[dict[str, Any]] = []
    if options.mode == "resume":
        status_rows.extend(read_jsonl(status_path))

    processed_repositories = 0
    completed_repositories = 0
    warning_repositories = 0
    failed_repositories = 0
    written_commit_count = 0 if options.mode == "refresh" else count_jsonl_rows(commits_path)
    client: GithubApiClient | None = None

    for repo in repos:
        repo_id = int(repo["repo_id"])
        previous_status = prior_statuses.get(repo_id)
        if options.mode == "resume" and previous_status == "complete":
            continue

        if client is None:
            client = GithubApiClient(token=token)

        processed_repositories += 1
        status_record, commit_rows = process_repository(
            client=client,
            repo=repo,
            run_id=run_id,
            per_page=options.per_page,
            max_pages_per_repo=options.max_pages_per_repo,
            retry_count=options.retry_count,
        )

        status_rows.append(status_record)
        written_commit_count += append_jsonl(commits_path, commit_rows)

        if status_record["status"] == "complete":
            completed_repositories += 1
        elif status_record["status"] == "success_with_warning":
            warning_repositories += 1
        else:
            failed_repositories += 1

    write_jsonl(status_path, dedupe_status_rows(status_rows))

    manifest = {
        "run_id": run_id,
        "phase_name": "phase2_commit_ingestion",
        "command": "fetch-commits",
        "mode": options.mode,
        "per_page": options.per_page,
        "max_pages_per_repo": options.max_pages_per_repo,
        "retry_count": options.retry_count,
        "processed_repositories": processed_repositories,
        "completed_repositories": completed_repositories,
        "warning_repositories": warning_repositories,
        "failed_repositories": failed_repositories,
        "written_commit_count": written_commit_count,
        "input_files": {"repos_jsonl": str(repos_path)},
        "output_files": {
            "commits_jsonl": str(commits_path),
            "repo_status_jsonl": str(status_path),
        },
        "fetched_at": utc_now(),
    }
    write_json(manifest_path, manifest)

    return {
        "run_id": run_id,
        "processed_repositories": processed_repositories,
        "completed_repositories": completed_repositories,
        "warning_repositories": warning_repositories,
        "failed_repositories": failed_repositories,
        "commits_path": commits_path,
        "status_path": status_path,
        "manifest_path": manifest_path,
    }


def resolve_repo_input(options: FetchCommitsOptions, output_root: Path) -> tuple[Path, str]:
    """Resolve the input repository list from either a run ID or a specific file path."""
    if options.run_id is not None:
        return (
            output_root / options.run_id / "phase1_repository_sampling" / "repos.jsonl",
            options.run_id,
        )

    assert options.repos_file is not None
    repos_path = options.repos_file.resolve()
    repos = read_jsonl(repos_path)
    if not repos:
        raise ValueError(f"No repositories found in {repos_path}.")
    return repos_path, str(repos[0]["run_id"])


def process_repository(
    client: GithubApiClient,
    repo: dict[str, Any],
    run_id: str,
    per_page: int,
    max_pages_per_repo: int,
    retry_count: int,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Fetch all commits for a single repository, handling pagination and errors."""
    full_name = repo["full_name"]
    fetched_at = utc_now()

    try:
        repository = with_retries(
            lambda: client.get_repository(full_name),
            retry_count=retry_count,
        )
        branch = repository["default_branch"]
        commit_rows: list[dict[str, Any]] = []
        page = 1
        last_page_size = 0

        while page <= max_pages_per_repo:
            commits = with_retries(
                lambda page_number=page: client.list_commits(
                    full_name=full_name,
                    branch=branch,
                    page=page_number,
                    per_page=per_page,
                ),
                retry_count=retry_count,
            )
            if not commits:
                break

            last_page_size = len(commits)
            commit_rows.extend(
                normalize_commit_record(
                    repo=repo,
                    repository=repository,
                    commit_payload=commit_payload,
                    run_id=run_id,
                    branch=branch,
                    page_number=page,
                    fetched_at=fetched_at,
                )
                for commit_payload in commits
            )

            if len(commits) < per_page:
                break

            page += 1

        truncated = bool(commit_rows) and page > max_pages_per_repo and last_page_size == per_page
        status = "success_with_warning" if truncated else "complete"
        status_record = {
            "run_id": run_id,
            "repo_id": repo["repo_id"],
            "repo_full_name": full_name,
            "status": status,
            "commit_count": len(commit_rows),
            "default_branch_at_fetch": branch,
            "truncated": truncated,
            "truncation_reason": "max_pages" if truncated else None,
            "failure_reason": None,
            "fetched_at": fetched_at,
        }
        return status_record, commit_rows
    except GithubApiError as exc:
        status_record = {
            "run_id": run_id,
            "repo_id": repo["repo_id"],
            "repo_full_name": full_name,
            "status": "failed",
            "commit_count": 0,
            "default_branch_at_fetch": None,
            "truncated": False,
            "truncation_reason": None,
            "failure_reason": str(exc),
            "fetched_at": fetched_at,
        }
        return status_record, []


def normalize_commit_record(
    repo: dict[str, Any],
    repository: dict[str, Any],
    commit_payload: dict[str, Any],
    run_id: str,
    branch: str,
    page_number: int,
    fetched_at: str,
) -> dict[str, Any]:
    """Normalize a raw GitHub commit payload into our internal schema."""
    commit = commit_payload["commit"]
    author = commit.get("author") or {}
    committer = commit.get("committer") or {}
    return {
        "run_id": run_id,
        "repo_id": repo["repo_id"],
        "repo_full_name": repo["full_name"],
        "repo_html_url": repo["html_url"],
        "default_branch_at_fetch": branch,
        "sha": commit_payload["sha"],
        "commit_key": f"{repo['repo_id']}:{commit_payload['sha']}",
        "parent_shas": [parent["sha"] for parent in commit_payload.get("parents", [])],
        "author_name": author.get("name"),
        "author_email": author.get("email"),
        "author_date": author.get("date"),
        "committer_name": committer.get("name"),
        "committer_email": committer.get("email"),
        "committer_date": committer.get("date"),
        "message": commit.get("message"),
        "html_url": commit_payload.get("html_url"),
        "fetched_at": fetched_at,
        "source_endpoint": f"/repos/{repository['full_name']}/commits",
        "page_number": page_number,
        "truncated": False,
    }


def with_retries(operation: Any, retry_count: int) -> Any:
    """Execute a function with a specified number of retries on GitHubApiError."""
    last_error: Exception | None = None
    for _ in range(retry_count + 1):
        try:
            return operation()
        except GithubApiError as exc:
            last_error = exc
    assert last_error is not None
    raise last_error


def load_status_index(path: Path) -> dict[int, str]:
    """Load an index of repository processing statuses to support resumption."""
    rows = read_jsonl(path)
    latest_by_repo: dict[int, str] = {}
    for row in rows:
        latest_by_repo[int(row["repo_id"])] = row["status"]
    return latest_by_repo


def dedupe_status_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Deduplicate status records, keeping only the latest record for each repository."""
    latest_by_repo: dict[int, dict[str, Any]] = {}
    order: list[int] = []
    for row in rows:
        repo_id = int(row["repo_id"])
        if repo_id not in latest_by_repo:
            order.append(repo_id)
        latest_by_repo[repo_id] = row
    return [latest_by_repo[repo_id] for repo_id in order]


def count_jsonl_rows(path: Path) -> int:
    """Return the number of lines in a JSONL file."""
    if not path.exists():
        return 0
    return len(path.read_text(encoding="utf-8").splitlines())

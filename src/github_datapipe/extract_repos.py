from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import requests
from dotenv import load_dotenv

from github_datapipe.config import GithubConfig

load_dotenv()


class GithubApiError(RuntimeError):
    """Raised when GitHub responds with an error payload."""


@dataclass(frozen=True)
class SampleReposOptions:
    """
        To set configuration options for the GitHub repository sampling run.
        Attributes:
            1. count (int): The total number of unique repositories to collect. Must be > 0. Defaults to GithubConfig.default_repo_count
            2. output_root: The base directory where the run folder will be created to store the search repository data.
            3. query: The github search string using github offered query params.
            4. per_page: The number of results to fetch per API call. Max is 100.
            5. mode: 'fresh' (starting a fresh run) or "append-deduped" (if you want to resume half-done previous run and avoid duplicates).
            6. run_id: To keep a trace of current run by giving it a unique id.
    """
    count: int = GithubConfig.default_repo_count
    output_root: Path = Path(GithubConfig.default_output_root)
    query: str = GithubConfig.default_query
    per_page: int = GithubConfig.default_per_page
    mode: str = "append-deduped"
    run_id: str | None = None


def resolve_query(query_override: str | None) -> str:
    """ To override default query params with user inserted query params. """
    return query_override.strip() if query_override else GithubConfig.default_query


class GithubRepoSampler:
    def __init__(self, token: str, session: requests.Session | None = None) -> None:
        """
            Everytime an instance of GithubRepoSampler is created, this method will be called first to open a session and set headers.
            Args:
                token (str): A valid GitHub Personal Access Token (PAT).
                session (requests.Session | None, optional): An existing session to use. If None, a new session is created.
        """
        self._session = session or requests.Session()
        self._session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {token}",
                "X-GitHub-Api-Version": GithubConfig.api_version,
                "User-Agent": GithubConfig.user_agent,
            }
        )

    def search_repositories(self, query: str, page: int, per_page: int) -> dict[str, Any]:
        """
            Calls github's /search/repositories endpoint passing query params and other.

            Args:
                query (str): The GitHub-formatted search query string.
                page (int): The specific page of results to fetch.
                per_page (int): The number of items to return per page (max 100).

            Returns:
                dict[str, Any]: The raw JSON payload returned by the GitHub API.

            Raises:
                GithubApiError: If the API responds with an HTTP status code >= 400 
        """
        response = self._session.get(
            f"{GithubConfig.base_url}{GithubConfig.search_repositories_endpoint}",
            params={"q": query, "page": page, "per_page": per_page},
            timeout=30,
        )
        if response.status_code >= 400:
            try:
                payload = response.json()
            except ValueError:
                payload = {"message": response.text}
            message = payload.get("message", "GitHub API request failed")
            raise GithubApiError(f"GitHub search failed ({response.status_code}): {message}")
        return response.json()


def sample_repositories(options: SampleReposOptions) -> dict[str, Any]:
    """
        Orchestrates the end-to-end execution of a GitHub repository data pull.

        This function handles the complete lifecycle of a sampling run: validating credentials,
        setting up the local file system for the run, managing state to prevent duplicate 
        downloads, paginating through the GitHub Search API, and saving the normalized data.

        Effects:
            - Creates a timestamped run directory inside `options.output_root`.
            - Writes newly fetched repository data to `repos.jsonl`.
            - Writes or updates a global `seen_repo_ids.json` tracker file.
            - Writes a `manifest.json` logging the run's parameters and results.

        Args:
            options (SampleReposOptions): The configuration parameters for the run.

        Returns:
            dict[str, Any]: A summary dictionary containing the `run_id`, the total 
                `count_collected`, and the absolute paths to the generated output files.
    """
    # 1. SETUP: Validate the token and creds
    github_token = os.getenv("github_token")
    if not github_token:
        raise ValueError("GitHub token is not available in .env as `github_token`.")

    if options.count <= 0:
        raise ValueError("`count` must be greater than 0.")

    # 2. FILE SYSTEM: Create isolated folders for this specific run
    run_id = options.run_id or build_run_id()
    output_root = options.output_root.resolve() # returns an absolute path
    run_root = output_root / run_id # isolated folder created for one single execution (or "run") of this script.
    phase1_root = run_root / "phase1" # the search phase is phase 1
    phase1_root.mkdir(parents=True, exist_ok=True) 

    # Define exact file paths for where data will live
    seen_index_path = output_root / "seen_repo_ids.json" # Notes the last seen repo's id
    repos_path = phase1_root / "repos.jsonl" # Actual repo metadata
    manifest_path = phase1_root / "manifest.json" # log entry

    # 3. STATE MGMT: seen_repo_ids will make sure that duplicated data doesn't end up in the result
    seen_repo_ids = set() if options.mode == "fresh" else load_seen_repo_ids(seen_index_path)
    current_run_seen_repo_ids: set[int] = set()

    # 4. NETWORK SETUP: Initialize the session wrapper
    sampler = GithubRepoSampler(token=github_token)
    accepted_repos: list[dict[str, Any]] = []
    page = 1
    total_count: int | None = None

    # 5. THE MAIN LOOP: Keep fetching until the requested target count is hit
    while len(accepted_repos) < options.count:
        payload = sampler.search_repositories(
            query=options.query,
            page=page,
            per_page=options.per_page,
        )
        # Github Search API response = JSON Object containing { search metadata, items: [{ repo obj1 }, { repo obj 2} ...] }
        items = payload.get("items", []) 
        total_count = payload.get("total_count", total_count) # the number of the repos matching your query at exact moment in time
        
        # Break safety: If GitHub returns an empty list, we've exhausted all results of current api call
        if not items:
            break

        sampled_at = utc_now() # to keep note of current time incase we need to revise it

        # Process each repository in the current result present in items
        for repo in items:
            repo_id = int(repo["id"])
            if repo_id in seen_repo_ids or repo_id in current_run_seen_repo_ids:
                continue

            normalized_repo = normalize_repo_record(
                repo=repo,
                run_id=run_id,
                sample_query=options.query,
                sample_page=page,
                sampled_at=sampled_at,
            )
            accepted_repos.append(normalized_repo)
            current_run_seen_repo_ids.add(repo_id)

            if len(accepted_repos) >= options.count:
                break

        page += 1

    write_jsonl(repos_path, accepted_repos)
    if options.mode != "fresh":
        seen_repo_ids.update(current_run_seen_repo_ids)
        write_json(seen_index_path, sorted(seen_repo_ids))

    # manifest is a log object that denotes what kind of input was given to achieve certain output.
    manifest = {
        "run_id": run_id,
        "command": "sample-repos",
        "resolved_query": options.query,
        "count_requested": options.count,
        "count_collected": len(accepted_repos),
        "per_page": options.per_page,
        "mode": options.mode,
        "page_count_scanned": max(page - 1, 0),
        "github_total_count": total_count,
        "output_files": {
            "repos_jsonl": str(repos_path),
            "seen_repo_ids_json": str(seen_index_path) if options.mode != "fresh" else None,
        },
        "sampled_at": utc_now(),
    }
    write_json(manifest_path, manifest)

    return {
        "run_id": run_id,
        "count_collected": len(accepted_repos),
        "repos_path": repos_path,
        "manifest_path": manifest_path,
        "seen_index_path": seen_index_path if options.mode != "fresh" else None,
    }


def normalize_repo_record(
    repo: dict[str, Any],
    run_id: str,
    sample_query: str,
    sample_page: int,
    sampled_at: str,
) -> dict[str, Any]:
    
    """
        Extracts and flattens relevant fields from a raw GitHub repository payload.

        Args:
            repo (dict[str, Any]): The raw JSON dictionary for a single repository 
                as returned by the GitHub API.
            run_id (str): The unique identifier for the current sampling run.
            sample_query (str): The search string used to find this repository.
            sample_page (int): The pagination page number this repository was found on.
            sampled_at (str): ISO-8601 formatted timestamp of when the record was fetched.

        Returns:
            dict[str, Any]: A flat dictionary containing the filtered repository metrics 
            (e.g., repo_id, language, stargazers_count, size_kb) and traceability data.
    """
    return {
        "run_id": run_id,
        "repo_id": repo["id"],
        "full_name": repo["full_name"],
        "html_url": repo["html_url"],
        "api_url": repo["url"],
        "default_branch": repo.get("default_branch"),
        "language": repo.get("language"),
        "description": repo.get("description"),
        "stargazers_count": repo.get("stargazers_count"),
        "size_kb": repo.get("size"),
        "fork": repo.get("fork"),
        "archived": repo.get("archived"),
        "visibility": repo.get("visibility"),
        "sample_query": sample_query,
        "sample_page": sample_page,
        "sampled_at": sampled_at,
    }


def load_seen_repo_ids(path: Path) -> set[int]:
    if not path.exists():
        return set()
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {int(repo_id) for repo_id in payload}


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row))
            handle.write("\n")


def build_run_id() -> str:
    return f"run-{datetime.now(tz=UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"


def utc_now() -> str:
    return datetime.now(tz=UTC).isoformat()
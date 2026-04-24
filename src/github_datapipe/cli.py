from __future__ import annotations

import argparse
from pathlib import Path

from github_datapipe.core.config import GithubConfig
# Phase1 is concerned with querying the repo data
from github_datapipe.phases.phase1_repository_sampling.service import (
    SampleReposOptions,
    resolve_query,
    sample_repositories,
)
# Phase 2 is concerned with downloading the commit data for repos collected in phase 1
from github_datapipe.phases.phase2_commit_ingestion.service import (
    FetchCommitsOptions,
    fetch_commits,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="GitHub data pipeline CLI")
    subparsers = parser.add_subparsers(dest="command", required=True)

    sample_parser = subparsers.add_parser(
        "sample-repos",
        help="Collect repositories from GitHub Search and save phase 1 outputs.",
    )
    sample_parser.add_argument(
        "--count",
        type=int,
        default=GithubConfig.default_repo_count,
        help=f"Number of repositories to sample. Defaults to {GithubConfig.default_repo_count}.",
    )
    sample_parser.add_argument(
        "--query",
        type=str,
        default=None,
        help="Optional raw GitHub repository search query. Replaces config defaults when provided.",
    )
    sample_parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(GithubConfig.default_output_root),
        help=f"Directory where run outputs are stored. Defaults to `{GithubConfig.default_output_root}`.",
    )
    sample_parser.add_argument(
        "--mode",
        choices=("append-deduped", "fresh"),
        default="append-deduped",
        help="Whether to dedupe against the persisted seen-repo index or start a fresh phase-1 run.",
    )
    sample_parser.add_argument(
        "--per-page",
        type=int,
        default=GithubConfig.default_per_page,
        help=f"GitHub Search page size. Defaults to {GithubConfig.default_per_page}.",
    )
    sample_parser.add_argument(
        "--run-id",
        type=str,
        default=None,
        help="Optional run identifier. If omitted, a run id is generated automatically.",
    )

    commit_parser = subparsers.add_parser(
        "fetch-commits",
        help="Fetch commit history for repositories collected in phase 1.",
    )
    commit_input = commit_parser.add_mutually_exclusive_group(required=True)
    commit_input.add_argument(
        "--run-id",
        type=str,
        help="Run identifier whose phase 1 repository dataset should be consumed.",
    )
    commit_input.add_argument(
        "--repos-file",
        type=Path,
        help="Path to a phase 1 repos.jsonl file.",
    )
    commit_parser.add_argument(
        "--output-root",
        type=Path,
        default=Path(GithubConfig.default_output_root),
        help=f"Directory where run outputs are stored. Defaults to `{GithubConfig.default_output_root}`.",
    )
    commit_parser.add_argument(
        "--mode",
        choices=("refresh", "resume"),
        default="refresh",
        help="Whether to fetch all repositories from scratch or skip those already marked complete.",
    )
    commit_parser.add_argument(
        "--max-pages-per-repo",
        type=int,
        default=GithubConfig.default_max_pages_per_repo,
        help=(
            "Maximum number of commit pages to fetch per repository. "
            f"Defaults to {GithubConfig.default_max_pages_per_repo}."
        ),
    )
    commit_parser.add_argument(
        "--per-page",
        type=int,
        default=GithubConfig.default_per_page,
        help=f"GitHub commit page size. Defaults to {GithubConfig.default_per_page}.",
    )
    commit_parser.add_argument(
        "--retry-count",
        type=int,
        default=GithubConfig.default_retry_count,
        help=f"Number of retries for repository metadata and commit requests. Defaults to {GithubConfig.default_retry_count}.",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.command == "sample-repos":
        options = SampleReposOptions(
            count=args.count,
            output_root=args.output_root,
            query=resolve_query(args.query),
            per_page=args.per_page,
            mode=args.mode,
            run_id=args.run_id,
        )
        result = sample_repositories(options)
        print(f"Run ID: {result['run_id']}")
        print(f"Collected repositories: {result['count_collected']}")
        print(f"Repositories file: {result['repos_path']}")
        print(f"Manifest file: {result['manifest_path']}")
        if result["seen_index_path"] is not None:
            print(f"Seen repo index: {result['seen_index_path']}")
        return 0

    if args.command == "fetch-commits":
        options = FetchCommitsOptions(
            output_root=args.output_root,
            run_id=args.run_id,
            repos_file=args.repos_file,
            mode=args.mode,
            per_page=args.per_page,
            max_pages_per_repo=args.max_pages_per_repo,
            retry_count=args.retry_count,
        )
        result = fetch_commits(options)
        print(f"Run ID: {result['run_id']}")
        print(f"Processed repositories: {result['processed_repositories']}")
        print(f"Completed repositories: {result['completed_repositories']}")
        print(f"Warning repositories: {result['warning_repositories']}")
        print(f"Failed repositories: {result['failed_repositories']}")
        print(f"Commits file: {result['commits_path']}")
        print(f"Status file: {result['status_path']}")
        print(f"Manifest file: {result['manifest_path']}")
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

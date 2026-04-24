"""
Command-line interface for the GitHub data pipeline.

This module provides the entry point for the CLI, allowing users to run different
phases of the pipeline, such as repository sampling and commit ingestion.
"""

from __future__ import annotations

import click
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


@click.group()
def main() -> None:
    """
    GitHub data pipeline CLI.

    Use the subcommands to run different phases of the data extraction process.
    """
    pass



"""

"""
@main.command(name="sample-repos")
@click.option(
    "--count",
    type=int,
    default=GithubConfig.default_repo_count,
    help=f"Number of repositories to sample. Defaults to {GithubConfig.default_repo_count}.",
)
@click.option(
    "--query",
    type=str,
    default=GithubConfig.default_query,
    help="Optional raw GitHub repository search query. Replaces config defaults when provided.",
)
@click.option(
    "--output-root",
    type=click.Path(path_type=Path),
    default=Path(GithubConfig.default_output_root),
    help=f"Directory where run outputs are stored. Defaults to `{GithubConfig.default_output_root}`.",
)
@click.option(
    "--mode",
    type=click.Choice(["append-deduped", "fresh"]),
    default="fresh",
    help="Whether to dedupe against the persisted seen-repo index or start a fresh phase-1 run.",
)
@click.option(
    "--per-page",
    type=int,
    default=GithubConfig.default_per_page,
    help=f"GitHub Search page size. Defaults to {GithubConfig.default_per_page}.",
)
@click.option(
    "--run-id",
    type=str,
    default=None,
    help="Optional run identifier. If omitted, a run id is generated automatically.",
)
def sample_repos(
    count: int,
    query: str | None,
    output_root: Path,
    mode: str,
    per_page: int,
    run_id: str | None,
) -> None:
    """
    Collect repositories from GitHub Search and save phase 1 outputs.

    This command searches for repositories matching criteria and saves their metadata
    to a JSONL file for further processing.
    """
    options = SampleReposOptions(
        count=count,
        output_root=output_root,
        query=resolve_query(query),
        per_page=per_page,
        mode=mode,
        run_id=run_id,
    )
    result = sample_repositories(options)
    click.echo(f"Run ID: {result['run_id']}")
    click.echo(f"Collected repositories: {result['count_collected']}")
    click.echo(f"Repositories file: {result['repos_path']}")
    click.echo(f"Manifest file: {result['manifest_path']}")
    if result["seen_index_path"] is not None:
        click.echo(f"Seen repo index: {result['seen_index_path']}")


@main.command(name="fetch-commits")
@click.option(
    "--run-id",
    type=str,
    required = True,
    help="Run identifier whose phase 1 repository dataset should be consumed.",
)
@click.option(
    "--repos-file",
    type=click.Path(exists=True, path_type=Path),
    help="Path to a phase 1 repos.jsonl file.",
)
@click.option(
    "--output-root",
    type=click.Path(path_type=Path),
    default=Path(GithubConfig.default_output_root),
    help=f"Directory where run outputs are stored. Defaults to `{GithubConfig.default_output_root}`.",
)
@click.option(
    "--mode",
    type=click.Choice(["refresh", "resume"]),
    default="refresh",
    help="Whether to fetch all repositories from scratch or skip those already marked complete.",
)
@click.option(
    "--max-pages-per-repo",
    type=int,
    default=GithubConfig.default_max_pages_per_repo,
    help=(
        "Maximum number of commit pages to fetch per repository. "
        f"Defaults to {GithubConfig.default_max_pages_per_repo}."
    ),
)
@click.option(
    "--per-page",
    type=int,
    default=GithubConfig.default_per_page,
    help=f"GitHub commit page size. Defaults to {GithubConfig.default_per_page}.",
)
@click.option(
    "--retry-count",
    type=int,
    default=GithubConfig.default_retry_count,
    help=f"Number of retries for repository metadata and commit requests. Defaults to {GithubConfig.default_retry_count}.",
)
def fetch_commits_cmd(
    run_id: str | None,
    repos_file: Path | None,
    output_root: Path,
    mode: str,
    max_pages_per_repo: int,
    per_page: int,
    retry_count: int,
) -> None:
    """
    Fetch commit history for repositories collected in phase 1.

    This command reads a list of repositories and downloads their commit history 
    using the GitHub API.
    """
    if not run_id and not repos_file:
        raise click.UsageError("Must provide either --run-id or --repos-file")
    if run_id and repos_file:
        raise click.UsageError("Cannot provide both --run-id and --repos-file")

    options = FetchCommitsOptions(
        output_root=output_root,
        run_id=run_id,
        repos_file=repos_file,
        mode=mode,
        per_page=per_page,
        max_pages_per_repo=max_pages_per_repo,
        retry_count=retry_count,
    )
    result = fetch_commits(options)
    click.echo(f"Run ID: {result['run_id']}")
    click.echo(f"Processed repositories: {result['processed_repositories']}")
    click.echo(f"Completed repositories: {result['completed_repositories']}")
    click.echo(f"Warning repositories: {result['warning_repositories']}")
    click.echo(f"Failed repositories: {result['failed_repositories']}")
    click.echo(f"Commits file: {result['commits_path']}")
    click.echo(f"Status file: {result['status_path']}")
    click.echo(f"Manifest file: {result['manifest_path']}")


if __name__ == "__main__":
    main()

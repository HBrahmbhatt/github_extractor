"""
Configuration settings for the GitHub data pipeline.

This module defines the GithubConfig dataclass, which holds default values
and endpoints for the GitHub API and the local execution environment.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GithubConfig:
    """
    Centralized configuration for the GitHub data pipeline.

    Attributes:
        base_url: The root URL for the GitHub API.
        api_version: The version of the GitHub API to use.
        search_repositories_endpoint: The endpoint for searching repositories.
        default_repo_count: Default number of repositories to sample.
        default_per_page: Default results per page for API requests.
        default_output_root: Default root directory for output files.
        default_query: Default search query for repository sampling.
        default_max_pages_per_repo: Default maximum pages of commits to fetch per repository.
        default_retry_count: Default number of retries for failed API requests.
        user_agent: User agent string to send with GitHub API requests.
    """
    base_url: str = "https://api.github.com"
    api_version: str = "2022-11-28"
    search_repositories_endpoint: str = "/search/repositories"
    default_repo_count: int = 10
    default_per_page: int = 100
    default_output_root: str = "runs"
    default_query: str = "is:public stars:>10 size:>1000 archived:false fork:false created:>2025-07-15"
    default_max_pages_per_repo: int = 1
    default_retry_count: int = 2
    user_agent: str = "github-datapipe/0.1.0"


# The root directory of the project, used for resolving relative paths.
ROOT_DIR = Path(__file__).resolve().parents[2]

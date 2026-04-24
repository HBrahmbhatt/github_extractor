"""
GitHub API client for the data pipeline.

This module provides a wrapper around the GitHub REST API, handling authentication,
headers, and common requests such as searching repositories and listing commits.
"""

from __future__ import annotations

from typing import Any

import requests

from github_datapipe.core.config import GithubConfig


class GithubApiError(RuntimeError):
    """Raised when GitHub responds with an error payload."""


class GithubApiClient:
    """
    A client for interacting with the GitHub REST API.

    Handles session management, authentication headers, and provides methods
    for specific API endpoints.
    """
    def __init__(self, token: str, session: requests.Session | None = None) -> None:
        """
        Initialize the client with a GitHub token.

        Args:
            token: GitHub Personal Access Token (PAT).
            session: Optional pre-configured requests session.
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
        Search for repositories matching a query.

        Args:
            query: Raw GitHub search query string.
            page: Page number to retrieve.
            per_page: Number of items per page.

        Returns:
            The JSON response payload from GitHub.
        """
        return self._get_api_resp(
            GithubConfig.search_repositories_endpoint,
            params={"q": query, "page": page, "per_page": per_page},
        )

    def get_repository(self, full_name: str) -> dict[str, Any]:
        """
        Retrieve metadata for a single repository.

        Args:
            full_name: The full name of the repository (e.g., 'owner/repo').

        Returns:
            The JSON response payload from GitHub.
        """
        return self._get_api_resp(f"/repos/{full_name}")

    def list_commits(self, full_name: str, branch: str, page: int, per_page: int) -> list[dict[str, Any]]:
        """
        List commits for a specific repository and branch.

        Args:
            full_name: The full name of the repository.
            branch: The branch name (or SHA) to list commits from.
            page: Page number to retrieve.
            per_page: Number of items per page.

        Returns:
            A list of commit data payloads.
        """
        return self._get_api_resp(
            f"/repos/{full_name}/commits",
            params={"sha": branch, "page": page, "per_page": per_page},
        )

    def _get_api_resp(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """
        Perform a GET request and return the JSON response.

        Args:
            path: The API path (excluding the base URL).
            params: Optional query parameters.

        Raises:
            GithubApiError: If the request fails or returns an error status code.
        """
        response = self._session.get(
            f"{GithubConfig.base_url}{path}",
            params=params,
            timeout=30,
        )
        if response.status_code >= 400:
            try:
                payload = response.json()
            except ValueError:
                payload = {"message": response.text}
            message = payload.get("message", "GitHub API request failed")
            raise GithubApiError(f"GitHub request failed ({response.status_code}): {message}")
        return response.json()

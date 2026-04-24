from __future__ import annotations

from typing import Any

import requests

from github_datapipe.core.config import GithubConfig


class GithubApiError(RuntimeError):
    """Raised when GitHub responds with an error payload."""


class GithubApiClient:
    def __init__(self, token: str, session: requests.Session | None = None) -> None:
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
        return self._get_json(
            GithubConfig.search_repositories_endpoint,
            params={"q": query, "page": page, "per_page": per_page},
        )

    def get_repository(self, full_name: str) -> dict[str, Any]:
        return self._get_json(f"/repos/{full_name}")

    def list_commits(self, full_name: str, branch: str, page: int, per_page: int) -> list[dict[str, Any]]:
        return self._get_json(
            f"/repos/{full_name}/commits",
            params={"sha": branch, "page": page, "per_page": per_page},
        )

    def _get_json(self, path: str, params: dict[str, Any] | None = None) -> Any:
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

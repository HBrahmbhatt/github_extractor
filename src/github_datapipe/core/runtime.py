"""
Runtime environment and utility helpers.

Handles loading environment variables (like GitHub tokens), generating
unique run identifiers, and providing consistent UTC timestamps.
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

from dotenv import load_dotenv

load_dotenv()


def require_github_token() -> str:
    """
    Ensure a GitHub token is available in the environment.

    Raises:
        ValueError: If the `github_token` environment variable is missing.
    """
    github_token = os.getenv("github_token")
    if not github_token:
        raise ValueError("GitHub token is not available in .env as `github_token`.")
    return github_token


def build_run_id() -> str:
    """Generate a unique run ID based on the current timestamp and a random suffix."""
    return f"run-{datetime.now(tz=UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"


def utc_now() -> str:
    """Return the current UTC time in ISO 8601 format."""
    return datetime.now(tz=UTC).isoformat()

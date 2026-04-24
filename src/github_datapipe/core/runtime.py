from __future__ import annotations

import os
from datetime import UTC, datetime
from uuid import uuid4

from dotenv import load_dotenv

load_dotenv()


def require_github_token() -> str:
    github_token = os.getenv("github_token")
    if not github_token:
        raise ValueError("GitHub token is not available in .env as `github_token`.")
    return github_token


def build_run_id() -> str:
    return f"run-{datetime.now(tz=UTC).strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:8]}"


def utc_now() -> str:
    return datetime.now(tz=UTC).isoformat()

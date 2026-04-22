from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True) # This makes the class immutable so in the process, we do not accidently change the variable values of this
class GithubConfig:
    base_url: str = "https://api.github.com"
    api_version: str = "2022-11-28"
    search_repositories_endpoint: str = "/search/repositories"
    default_repo_count: int = 10
    default_per_page: int = 100
    default_output_root: str = "runs"
    default_query: str = "is:public stars:>10 size:>1000 archived:false fork:false created:>2025-07-15"
    user_agent: str = "github-datapipe/0.1.0"




ROOT_DIR = Path(__file__).resolve().parent

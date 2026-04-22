from __future__ import annotations

import argparse
from pathlib import Path

from github_datapipe.config import GithubConfig
from github_datapipe.extract_repos import SampleReposOptions, resolve_query, sample_repositories

### parser that unpacks the command line args passed as queries and 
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
        # result will return output from the extract repo's sample_repositories
        result = sample_repositories(options)
        print(f"Run ID: {result['run_id']}")
        print(f"Collected repositories: {result['count_collected']}")
        print(f"Repositories file: {result['repos_path']}")
        print(f"Manifest file: {result['manifest_path']}")
        if result["seen_index_path"] is not None:
            print(f"Seen repo index: {result['seen_index_path']}")
        return 0

    parser.error(f"Unsupported command: {args.command}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

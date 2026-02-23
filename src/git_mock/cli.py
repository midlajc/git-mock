from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .config import ConfigError, load_config
from .git_reader import GitError, ensure_branch_exists, ensure_git_repository
from .replay import ImportPlan, build_import_plan, execute_import, validate_mock_repo
from .state import STATE_FILE, StateError, load_state


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="git-mock", description="Replay source commits into a mock git repo")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate", help="Validate config and repository accessibility")
    validate_parser.add_argument("--config", required=True, type=Path, help="Path to git-mock YAML config")
    validate_parser.add_argument(
        "--mock-repo",
        type=Path,
        default=Path.cwd(),
        help="Path to the target mock repository (defaults to current directory)",
    )

    import_parser = subparsers.add_parser("import", help="Import commits from source repos")
    import_parser.add_argument("--config", required=True, type=Path, help="Path to git-mock YAML config")
    import_parser.add_argument(
        "--mock-repo",
        type=Path,
        default=Path.cwd(),
        help="Path to the target mock repository (defaults to current directory)",
    )
    import_parser.add_argument("--dry-run", action="store_true", help="Print plan without writing files/commits")
    import_parser.add_argument("--verbose", action="store_true", help="Print detailed per-repo stats")

    return parser


def _validate_sources(config_path: Path, mock_repo_path: Path) -> None:
    config = load_config(config_path)
    for repo in config.repos:
        ensure_git_repository(repo.path)
        ensure_branch_exists(repo.path, repo.branch)
    validate_mock_repo(mock_repo_path)


def _print_plan(plan: ImportPlan, *, verbose: bool) -> None:
    if verbose:
        for stats in plan.per_repo_stats:
            print(
                f"repo={stats.repo_slug} scanned={stats.total_scanned} matched={stats.matched_filters} "
                f"duplicates={stats.skipped_as_duplicate} selected={stats.selected_for_import}"
            )

    print(f"planned_commits={len(plan.commits)}")
    if verbose:
        for commit in plan.commits:
            subject = commit.message.strip().splitlines()[0] if commit.message.strip() else "(empty message)"
            print(f"  - {commit.author_date.isoformat()} {commit.repo_slug} {commit.sha[:12]} {subject}")


def run(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        mock_repo_path = args.mock_repo.expanduser().resolve()

        if args.command == "validate":
            _validate_sources(args.config, mock_repo_path)
            print("validation: ok")
            return 0

        config = load_config(args.config)
        branch = validate_mock_repo(mock_repo_path)

        state = load_state(mock_repo_path / STATE_FILE)
        plan = build_import_plan(config, state)

        _print_plan(plan, verbose=args.verbose)
        imported = execute_import(
            config,
            state,
            plan,
            mock_repo_path,
            dry_run=args.dry_run,
        )

        if args.dry_run:
            print(f"dry_run: would_import={imported} branch={branch}")
        else:
            print(f"import: imported={imported} branch={branch}")
        return 0

    except (ConfigError, GitError, StateError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def main() -> None:
    raise SystemExit(run())


if __name__ == "__main__":
    main()

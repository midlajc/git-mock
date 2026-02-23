from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from .git_reader import GitError, ensure_branch_exists, ensure_git_repository, is_worktree_clean, read_commits, run_git
from .models import AppConfig, CommitRecord, RepoConfig, RepoSelectionStats
from .state import ImportState, STATE_FILE, has_sha, mark_sha_imported, save_state


@dataclass(frozen=True)
class ImportPlan:
    commits: list[CommitRecord]
    per_repo_stats: list[RepoSelectionStats]


def commit_matches_email(commit: CommitRecord, source_emails: list[str], rule: str) -> bool:
    normalized = {email.lower() for email in source_emails}
    author = commit.author_email.lower()
    committer = commit.committer_email.lower()

    if rule == "author":
        return author in normalized
    if rule == "committer":
        return committer in normalized
    if rule == "author_or_committer":
        return author in normalized or committer in normalized
    raise ValueError(f"Unsupported email match rule: {rule}")


def commit_in_date_range(commit: CommitRecord, start: datetime, end: datetime, timezone_name: str) -> bool:
    timezone = ZoneInfo(timezone_name)
    authored = commit.author_date.astimezone(timezone)
    return start <= authored <= end


def _select_repo_commits(config: AppConfig, repo: RepoConfig, state: ImportState) -> tuple[list[CommitRecord], RepoSelectionStats]:
    ensure_git_repository(repo.path)
    ensure_branch_exists(repo.path, repo.branch)

    scanned = read_commits(repo)
    matched = [
        commit
        for commit in scanned
        if commit_matches_email(commit, repo.source_emails, config.defaults.email_match)
        and commit_in_date_range(commit, repo.start, repo.end, repo.timezone)
    ]

    selected = [commit for commit in matched if not has_sha(state, repo.slug, commit.sha)]

    stats = RepoSelectionStats(
        repo_slug=repo.slug,
        total_scanned=len(scanned),
        matched_filters=len(matched),
        skipped_as_duplicate=len(matched) - len(selected),
        selected_for_import=len(selected),
    )
    return selected, stats


def build_import_plan(config: AppConfig, state: ImportState) -> ImportPlan:
    all_selected: list[CommitRecord] = []
    all_stats: list[RepoSelectionStats] = []

    for repo in config.repos:
        selected, stats = _select_repo_commits(config, repo, state)
        all_selected.extend(selected)
        all_stats.append(stats)

    all_selected.sort(key=lambda commit: (commit.author_date, commit.repo_slug, commit.sha))
    return ImportPlan(commits=all_selected, per_repo_stats=all_stats)


def _escape_message_for_line(message: str) -> str:
    return message.replace("\\", "\\\\").replace("\n", "\\n")


def _build_tracking_line(commit: CommitRecord) -> str:
    safe_message = _escape_message_for_line(commit.message)
    return (
        f"{commit.author_date.isoformat()}\t{commit.sha}\t{commit.repo_name}\t{commit.branch}\t"
        f"{commit.author_email}\t{commit.committer_email}\t{safe_message}\n"
    )


def _build_replay_message(commit: CommitRecord) -> str:
    core = commit.message.rstrip("\n")
    trailer = f"Source-Repo: {commit.repo_slug}\nSource-SHA: {commit.sha}"
    if core:
        return f"{core}\n\n{trailer}\n"
    return f"{trailer}\n"


def validate_mock_repo(mock_repo_path: Path) -> str:
    ensure_git_repository(mock_repo_path)
    branch = run_git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=mock_repo_path, check=False)
    if branch.returncode != 0:
        raise GitError("mock repo is in detached HEAD; check out a branch before import")
    return branch.stdout.strip()


def _commit_one(
    config: AppConfig,
    commit: CommitRecord,
    mock_repo_path: Path,
    state: ImportState,
) -> None:
    tracking_file = mock_repo_path / f"{commit.repo_slug}.txt"
    tracking_file.parent.mkdir(parents=True, exist_ok=True)
    with tracking_file.open("a", encoding="utf-8") as handle:
        handle.write(_build_tracking_line(commit))

    mark_sha_imported(state, commit.repo_slug, commit.sha)
    state_path = mock_repo_path / STATE_FILE
    save_state(state_path, state)

    run_git(["add", tracking_file.name, STATE_FILE], cwd=mock_repo_path)

    env = os.environ.copy()
    mapped_email = next(
        (repo.mock_email for repo in config.repos if repo.slug == commit.repo_slug and repo.mock_email),
        config.defaults.mock_email,
    )
    author_name = commit.author_name or config.defaults.target_name or "git-mock"
    env.update(
        {
            "GIT_AUTHOR_NAME": author_name,
            "GIT_AUTHOR_EMAIL": mapped_email,
            "GIT_COMMITTER_NAME": author_name,
            "GIT_COMMITTER_EMAIL": mapped_email,
            "GIT_AUTHOR_DATE": commit.author_date.isoformat(),
            "GIT_COMMITTER_DATE": commit.author_date.isoformat(),
        }
    )

    run_git(["commit", "-m", _build_replay_message(commit)], cwd=mock_repo_path, env=env)


def execute_import(
    config: AppConfig,
    state: ImportState,
    plan: ImportPlan,
    mock_repo_path: Path,
    *,
    dry_run: bool,
) -> int:
    if not dry_run and not is_worktree_clean(mock_repo_path, include_untracked=False):
        raise GitError("mock repo working tree is not clean")

    if dry_run:
        return len(plan.commits)

    imported = 0
    for commit in plan.commits:
        _commit_one(config, commit, mock_repo_path, state)
        imported += 1

    return imported

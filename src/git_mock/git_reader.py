from __future__ import annotations

from datetime import datetime
from pathlib import Path
import subprocess

from .models import CommitRecord, RepoConfig


class GitError(RuntimeError):
    pass


class GitCommandResult:
    def __init__(self, stdout: str, stderr: str, returncode: int) -> None:
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def run_git(args: list[str], cwd: Path, *, check: bool = True, env: dict[str, str] | None = None) -> GitCommandResult:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    result = GitCommandResult(proc.stdout, proc.stderr, proc.returncode)
    if check and proc.returncode != 0:
        stderr = proc.stderr.strip() or "(no stderr)"
        raise GitError(f"git {' '.join(args)} failed in {cwd}: {stderr}")
    return result


def ensure_git_repository(path: Path) -> None:
    run_git(["rev-parse", "--git-dir"], cwd=path)


def ensure_branch_exists(path: Path, branch: str) -> None:
    run_git(["show-ref", "--verify", f"refs/heads/{branch}"], cwd=path)


def current_branch(path: Path) -> str:
    result = run_git(["symbolic-ref", "--quiet", "--short", "HEAD"], cwd=path, check=False)
    if result.returncode != 0:
        raise GitError("mock repo is in detached HEAD; check out a branch before import")
    branch = result.stdout.strip()
    if not branch:
        raise GitError("unable to determine current branch")
    return branch


def is_worktree_clean(path: Path, *, include_untracked: bool = True) -> bool:
    args = ["status", "--porcelain"]
    if not include_untracked:
        args.append("--untracked-files=no")
    result = run_git(args, cwd=path)
    return result.stdout.strip() == ""


def read_commits(repo: RepoConfig) -> list[CommitRecord]:
    format_string = "%H%x1f%an%x1f%ae%x1f%cn%x1f%ce%x1f%aI%x1f%cI%x1f%B%x1e"
    args = [
        "log",
        repo.branch,
        f"--pretty=format:{format_string}",
    ]
    if not repo.include_merges:
        args.append("--no-merges")

    result = run_git(args, cwd=repo.path)
    payload = result.stdout
    if not payload.strip():
        return []

    commits: list[CommitRecord] = []
    for chunk in payload.strip("\x1e").split("\x1e"):
        if not chunk:
            continue
        parts = chunk.split("\x1f", 7)
        if len(parts) != 8:
            raise GitError(f"unexpected git log format in repo {repo.path}")
        (
            sha,
            author_name,
            author_email,
            committer_name,
            committer_email,
            author_date_raw,
            committer_date_raw,
            message,
        ) = parts

        commits.append(
            CommitRecord(
                repo_name=repo.name,
                repo_slug=repo.slug,
                repo_path=repo.path,
                branch=repo.branch,
                sha=sha,
                author_name=author_name,
                author_email=author_email,
                committer_name=committer_name,
                committer_email=committer_email,
                author_date=datetime.fromisoformat(author_date_raw),
                committer_date=datetime.fromisoformat(committer_date_raw),
                message=message,
            )
        )

    return commits

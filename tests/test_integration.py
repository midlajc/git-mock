from __future__ import annotations

import os
from pathlib import Path
import subprocess

import yaml

from git_mock.cli import run


def _run_git(cwd: Path, *args: str, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        text=True,
        capture_output=True,
        env=env,
        check=False,
    )
    if check and proc.returncode != 0:
        raise AssertionError(f"git {' '.join(args)} failed: {proc.stderr}")
    return proc


def _commit_env(*, author_email: str, committer_email: str, authored_at: str, name: str = "Dev") -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": name,
            "GIT_AUTHOR_EMAIL": author_email,
            "GIT_AUTHOR_DATE": authored_at,
            "GIT_COMMITTER_NAME": name,
            "GIT_COMMITTER_EMAIL": committer_email,
            "GIT_COMMITTER_DATE": authored_at,
        }
    )
    return env


def _init_repo(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _run_git(path, "init", "-b", "main")


def _make_commit(
    repo: Path,
    *,
    filename: str,
    content: str,
    message: str,
    author_email: str,
    committer_email: str,
    authored_at: str,
) -> None:
    (repo / filename).write_text(content, encoding="utf-8")
    _run_git(repo, "add", filename)
    _run_git(
        repo,
        "commit",
        "-m",
        message,
        env=_commit_env(
            author_email=author_email,
            committer_email=committer_email,
            authored_at=authored_at,
        ),
    )


def _write_config(mock_repo: Path, repo_entries: list[dict]) -> Path:
    payload = {
        "version": 1,
        "defaults": {
            "mock_email": "mock@example.com",
            "email_match": "author_or_committer",
        },
        "repos": repo_entries,
    }
    config_path = mock_repo / "git-mock.yml"
    config_path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return config_path


def _count_commits(repo: Path) -> int:
    proc = _run_git(repo, "rev-list", "--count", "HEAD", check=False)
    if proc.returncode != 0:
        return 0
    return int(proc.stdout.strip())


def _log_subjects(repo: Path) -> list[str]:
    proc = _run_git(repo, "log", "--format=%s", "--reverse", check=False)
    if proc.returncode != 0:
        return []
    return [line for line in proc.stdout.splitlines() if line.strip()]


def test_single_repo_import_and_idempotent(tmp_path: Path, monkeypatch, capsys) -> None:
    source_repo = tmp_path / "source"
    mock_repo = tmp_path / "mock"

    _init_repo(source_repo)
    _init_repo(mock_repo)

    _make_commit(
        source_repo,
        filename="a.txt",
        content="one",
        message="commit-one",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-03T10:00:00+00:00",
    )
    _make_commit(
        source_repo,
        filename="b.txt",
        content="two",
        message="commit-two",
        author_email="other@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-03T11:00:00+00:00",
    )

    config = _write_config(
        mock_repo,
        [
            {
                "name": "Source",
                "slug": "source",
                "path": str(source_repo),
                "branch": "main",
                "source_email": "dev@example.com",
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            }
        ],
    )

    monkeypatch.chdir(tmp_path)
    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo)]) == 0
    first = capsys.readouterr()
    assert "import: imported=2" in first.out

    assert _count_commits(mock_repo) == 2
    assert (mock_repo / "source.txt").exists()
    assert (mock_repo / ".git-mock-state.json").exists()

    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo)]) == 0
    second = capsys.readouterr()
    assert "import: imported=0" in second.out
    assert _count_commits(mock_repo) == 2


def test_import_supports_source_emails_list(tmp_path: Path, monkeypatch, capsys) -> None:
    source_repo = tmp_path / "source"
    mock_repo = tmp_path / "mock"

    _init_repo(source_repo)
    _init_repo(mock_repo)

    _make_commit(
        source_repo,
        filename="a.txt",
        content="one",
        message="commit-one",
        author_email="mail1@example.com",
        committer_email="mail1@example.com",
        authored_at="2025-01-03T10:00:00+00:00",
    )
    _make_commit(
        source_repo,
        filename="b.txt",
        content="two",
        message="commit-two",
        author_email="mail2@example.com",
        committer_email="mail2@example.com",
        authored_at="2025-01-03T11:00:00+00:00",
    )

    config = _write_config(
        mock_repo,
        [
            {
                "name": "Source",
                "slug": "source",
                "path": str(source_repo),
                "branch": "main",
                "source_emails": ["mail1@example.com", "mail2@example.com"],
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            }
        ],
    )

    monkeypatch.chdir(tmp_path)
    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo)]) == 0
    out = capsys.readouterr().out

    assert "import: imported=2" in out
    assert _count_commits(mock_repo) == 2


def test_multi_repo_global_chronological_order(tmp_path: Path, monkeypatch) -> None:
    repo_a = tmp_path / "repo-a"
    repo_b = tmp_path / "repo-b"
    mock_repo = tmp_path / "mock"

    _init_repo(repo_a)
    _init_repo(repo_b)
    _init_repo(mock_repo)

    _make_commit(
        repo_a,
        filename="a.txt",
        content="a",
        message="A late",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-02T12:00:00+00:00",
    )
    _make_commit(
        repo_b,
        filename="b.txt",
        content="b",
        message="B early",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-02T08:00:00+00:00",
    )

    config = _write_config(
        mock_repo,
        [
            {
                "name": "A",
                "slug": "repo-a",
                "path": str(repo_a),
                "branch": "main",
                "source_email": "dev@example.com",
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            },
            {
                "name": "B",
                "slug": "repo-b",
                "path": str(repo_b),
                "branch": "main",
                "source_email": "dev@example.com",
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            },
        ],
    )

    monkeypatch.chdir(tmp_path)
    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo)]) == 0

    assert _log_subjects(mock_repo) == ["B early", "A late"]


def test_merge_commit_is_imported(tmp_path: Path, monkeypatch) -> None:
    source_repo = tmp_path / "source"
    mock_repo = tmp_path / "mock"

    _init_repo(source_repo)
    _init_repo(mock_repo)

    _make_commit(
        source_repo,
        filename="base.txt",
        content="base",
        message="base",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-01T09:00:00+00:00",
    )

    _run_git(source_repo, "checkout", "-b", "feature")
    _make_commit(
        source_repo,
        filename="feature.txt",
        content="feature",
        message="feature",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-01T10:00:00+00:00",
    )

    _run_git(source_repo, "checkout", "main")
    _run_git(
        source_repo,
        "merge",
        "--no-ff",
        "feature",
        "-m",
        "merge feature",
        env=_commit_env(
            author_email="dev@example.com",
            committer_email="dev@example.com",
            authored_at="2025-01-01T11:00:00+00:00",
        ),
    )

    config = _write_config(
        mock_repo,
        [
            {
                "name": "Source",
                "slug": "source",
                "path": str(source_repo),
                "branch": "main",
                "source_email": "dev@example.com",
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            }
        ],
    )

    monkeypatch.chdir(tmp_path)
    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo)]) == 0

    subjects = _log_subjects(mock_repo)
    assert "merge feature" in subjects
    assert len(subjects) == 3


def test_dry_run_makes_no_commits_or_files(tmp_path: Path, monkeypatch, capsys) -> None:
    source_repo = tmp_path / "source"
    mock_repo = tmp_path / "mock"

    _init_repo(source_repo)
    _init_repo(mock_repo)

    _make_commit(
        source_repo,
        filename="one.txt",
        content="one",
        message="one",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-02T10:00:00+00:00",
    )

    config = _write_config(
        mock_repo,
        [
            {
                "name": "Source",
                "slug": "source",
                "path": str(source_repo),
                "branch": "main",
                "source_email": "dev@example.com",
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            }
        ],
    )

    monkeypatch.chdir(tmp_path)
    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo), "--dry-run"]) == 0
    out = capsys.readouterr().out

    assert "dry_run: would_import=1" in out
    assert _count_commits(mock_repo) == 0
    assert not (mock_repo / "source.txt").exists()
    assert not (mock_repo / ".git-mock-state.json").exists()


def test_dirty_mock_repo_fails(tmp_path: Path, monkeypatch, capsys) -> None:
    source_repo = tmp_path / "source"
    mock_repo = tmp_path / "mock"

    _init_repo(source_repo)
    _init_repo(mock_repo)

    _make_commit(
        source_repo,
        filename="one.txt",
        content="one",
        message="one",
        author_email="dev@example.com",
        committer_email="dev@example.com",
        authored_at="2025-01-02T10:00:00+00:00",
    )

    (mock_repo / "tracked.txt").write_text("tracked", encoding="utf-8")
    _run_git(mock_repo, "add", "tracked.txt")
    _run_git(
        mock_repo,
        "commit",
        "-m",
        "tracked",
        env=_commit_env(
            author_email="mock@example.com",
            committer_email="mock@example.com",
            authored_at="2025-01-01T00:00:00+00:00",
            name="Mock",
        ),
    )
    (mock_repo / "tracked.txt").write_text("modified", encoding="utf-8")

    config = _write_config(
        mock_repo,
        [
            {
                "name": "Source",
                "slug": "source",
                "path": str(source_repo),
                "branch": "main",
                "source_email": "dev@example.com",
                "timezone": "UTC",
                "start": "2025-01-01T00:00:00+00:00",
                "end": "2025-01-10T23:59:59+00:00",
            }
        ],
    )

    monkeypatch.chdir(tmp_path)
    assert run(["import", "--config", str(config), "--mock-repo", str(mock_repo)]) == 1
    err = capsys.readouterr().err

    assert "working tree is not clean" in err
    assert _count_commits(mock_repo) == 1

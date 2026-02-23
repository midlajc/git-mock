from __future__ import annotations

from datetime import datetime
from pathlib import Path

from git_mock.models import CommitRecord
from git_mock.replay import commit_in_date_range, commit_matches_email


def _commit(author_email: str, committer_email: str, authored_at: str) -> CommitRecord:
    return CommitRecord(
        repo_name="repo",
        repo_slug="repo",
        repo_path=Path("/tmp/repo"),
        branch="main",
        sha="abc123",
        author_name="Author",
        author_email=author_email,
        committer_name="Committer",
        committer_email=committer_email,
        author_date=datetime.fromisoformat(authored_at),
        committer_date=datetime.fromisoformat(authored_at),
        message="subject",
    )


def test_commit_matches_email_author_or_committer() -> None:
    commit = _commit("dev@example.com", "ci@example.com", "2025-01-01T10:00:00+00:00")
    assert commit_matches_email(commit, ["dev@example.com"], "author_or_committer")
    assert commit_matches_email(commit, ["ci@example.com"], "author_or_committer")
    assert commit_matches_email(commit, ["other@example.com", "ci@example.com"], "author_or_committer")
    assert not commit_matches_email(commit, ["other@example.com"], "author_or_committer")


def test_commit_in_date_range_inclusive_with_timezone() -> None:
    commit = _commit("dev@example.com", "dev@example.com", "2025-01-01T03:00:00+00:00")
    start = datetime.fromisoformat("2024-12-31T22:00:00-05:00")
    end = datetime.fromisoformat("2024-12-31T22:00:00-05:00")
    assert commit_in_date_range(commit, start, end, "America/New_York")

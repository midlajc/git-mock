from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class DefaultsConfig:
    mock_email: str
    target_name: str | None
    include_merges: bool
    email_match: str
    date_bounds: str
    branch_mode: str
    ordering: str
    timezone: str | None


@dataclass(frozen=True)
class RepoConfig:
    name: str
    slug: str
    path: Path
    branch: str
    source_emails: list[str]
    mock_email: str | None
    timezone: str
    start: datetime
    end: datetime
    include_merges: bool


@dataclass(frozen=True)
class AppConfig:
    version: int
    defaults: DefaultsConfig
    repos: list[RepoConfig]


@dataclass(frozen=True)
class CommitRecord:
    repo_name: str
    repo_slug: str
    repo_path: Path
    branch: str
    sha: str
    author_name: str
    author_email: str
    committer_name: str
    committer_email: str
    author_date: datetime
    committer_date: datetime
    message: str


@dataclass(frozen=True)
class RepoSelectionStats:
    repo_slug: str
    total_scanned: int
    matched_filters: int
    skipped_as_duplicate: int
    selected_for_import: int

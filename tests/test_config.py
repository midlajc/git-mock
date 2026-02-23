from __future__ import annotations

from pathlib import Path

import pytest

from git_mock.config import ConfigError, load_config


def test_load_config_success(tmp_path: Path) -> None:
    config_path = tmp_path / "git-mock.yml"
    config_path.write_text(
        """
version: 1
defaults:
  mock_email: mock@example.com
repos:
  - name: Work Repo
    slug: work-repo
    path: .
    branch: main
    source_email: dev@example.com
    timezone: UTC
    start: 2025-01-01T00:00:00+00:00
    end: 2025-01-31T23:59:59+00:00
""".strip()
        + "\n",
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.version == 1
    assert config.defaults.mock_email == "mock@example.com"
    assert len(config.repos) == 1
    assert config.repos[0].slug == "work-repo"


def test_load_config_rejects_invalid_email_match(tmp_path: Path) -> None:
    config_path = tmp_path / "git-mock.yml"
    config_path.write_text(
        """
version: 1
defaults:
  mock_email: mock@example.com
  email_match: invalid
repos:
  - name: Work Repo
    slug: work-repo
    path: .
    branch: main
    source_email: dev@example.com
    timezone: UTC
    start: 2025-01-01T00:00:00+00:00
    end: 2025-01-31T23:59:59+00:00
""".strip()
        + "\n",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError):
        load_config(config_path)


def test_load_config_supports_source_emails_list(tmp_path: Path) -> None:
    config_path = tmp_path / "git-mock.yml"
    config_path.write_text(
        """
version: 1
defaults:
  mock_email: mock@example.com
repos:
  - name: Work Repo
    slug: work-repo
    path: .
    branch: main
    source_emails:
      - dev@example.com
      - Dev@example.com
      - ci@example.com
    timezone: UTC
    start: 2025-01-01T00:00:00+00:00
    end: 2025-01-31T23:59:59+00:00
""".strip()
        + "\n",
        encoding="utf-8",
    )

    config = load_config(config_path)

    assert config.repos[0].source_emails == ["dev@example.com", "ci@example.com"]

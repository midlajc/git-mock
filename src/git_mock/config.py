from __future__ import annotations

from datetime import date, datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from .models import AppConfig, DefaultsConfig, RepoConfig


ALLOWED_EMAIL_MATCH = {"author", "committer", "author_or_committer"}
ALLOWED_DATE_BOUNDS = {"inclusive"}
ALLOWED_BRANCH_MODE = {"configured_single_branch"}
ALLOWED_ORDERING = {"global_chronological"}


class ConfigError(ValueError):
    pass


def _require_mapping(value: object, name: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{name} must be a mapping")
    return value


def _require_string(data: dict, key: str, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{context}.{key} must be a non-empty string")
    return value.strip()


def _parse_timezone(value: str, context: str) -> ZoneInfo:
    try:
        return ZoneInfo(value)
    except ZoneInfoNotFoundError as exc:
        raise ConfigError(f"{context}.timezone is not a valid IANA timezone: {value}") from exc


def _parse_datetime(value: object, tz: ZoneInfo, context: str, *, is_end: bool) -> datetime:
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, date):
        if is_end:
            dt = datetime.combine(value, time.max)
        else:
            dt = datetime.combine(value, time.min)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise ConfigError(f"{context} must be a non-empty datetime string")
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            try:
                day = date.fromisoformat(text)
            except ValueError as exc:
                raise ConfigError(f"{context} must be an ISO date/datetime") from exc
            if is_end:
                dt = datetime.combine(day, time.max)
            else:
                dt = datetime.combine(day, time.min)
    else:
        raise ConfigError(f"{context} must be an ISO date/datetime")

    if dt.tzinfo is None:
        return dt.replace(tzinfo=tz)
    return dt.astimezone(tz)


def _parse_defaults(raw_defaults: object) -> DefaultsConfig:
    data = _require_mapping(raw_defaults, "defaults")
    mock_email = _require_string(data, "mock_email", "defaults")
    target_name = data.get("target_name")
    if target_name is not None and (not isinstance(target_name, str) or not target_name.strip()):
        raise ConfigError("defaults.target_name must be a non-empty string when provided")

    include_merges = data.get("include_merges", True)
    if not isinstance(include_merges, bool):
        raise ConfigError("defaults.include_merges must be a boolean")

    email_match = data.get("email_match", "author_or_committer")
    if email_match not in ALLOWED_EMAIL_MATCH:
        raise ConfigError(
            f"defaults.email_match must be one of {sorted(ALLOWED_EMAIL_MATCH)}"
        )

    date_bounds = data.get("date_bounds", "inclusive")
    if date_bounds not in ALLOWED_DATE_BOUNDS:
        raise ConfigError(f"defaults.date_bounds must be one of {sorted(ALLOWED_DATE_BOUNDS)}")

    branch_mode = data.get("branch_mode", "configured_single_branch")
    if branch_mode not in ALLOWED_BRANCH_MODE:
        raise ConfigError(f"defaults.branch_mode must be one of {sorted(ALLOWED_BRANCH_MODE)}")

    ordering = data.get("ordering", "global_chronological")
    if ordering not in ALLOWED_ORDERING:
        raise ConfigError(f"defaults.ordering must be one of {sorted(ALLOWED_ORDERING)}")

    timezone = data.get("timezone")
    if timezone is not None and (not isinstance(timezone, str) or not timezone.strip()):
        raise ConfigError("defaults.timezone must be a non-empty string when provided")

    return DefaultsConfig(
        mock_email=mock_email,
        target_name=target_name.strip() if isinstance(target_name, str) else None,
        include_merges=include_merges,
        email_match=email_match,
        date_bounds=date_bounds,
        branch_mode=branch_mode,
        ordering=ordering,
        timezone=timezone.strip() if isinstance(timezone, str) else None,
    )


def _parse_source_emails(data: dict, context: str) -> list[str]:
    source_emails: list[str] = []
    seen: set[str] = set()

    raw_source_email = data.get("source_email")
    raw_source_emails = data.get("source_emails")

    if raw_source_email is not None:
        if not isinstance(raw_source_email, str) or not raw_source_email.strip():
            raise ConfigError(f"{context}.source_email must be a non-empty string")
        normalized = raw_source_email.strip()
        lowered = normalized.lower()
        if lowered not in seen:
            source_emails.append(normalized)
            seen.add(lowered)

    if raw_source_emails is not None:
        if not isinstance(raw_source_emails, list) or not raw_source_emails:
            raise ConfigError(f"{context}.source_emails must be a non-empty list of strings")
        for value in raw_source_emails:
            if not isinstance(value, str) or not value.strip():
                raise ConfigError(f"{context}.source_emails must contain non-empty strings")
            normalized = value.strip()
            lowered = normalized.lower()
            if lowered not in seen:
                source_emails.append(normalized)
                seen.add(lowered)

    if not source_emails:
        raise ConfigError(f"{context} must define source_email or source_emails")

    return source_emails


def _parse_repo(entry: object, defaults: DefaultsConfig, index: int) -> RepoConfig:
    data = _require_mapping(entry, f"repos[{index}]")
    context = f"repos[{index}]"

    name = _require_string(data, "name", context)
    slug = _require_string(data, "slug", context)
    path = Path(_require_string(data, "path", context)).expanduser().resolve()
    branch = _require_string(data, "branch", context)
    source_emails = _parse_source_emails(data, context)

    mock_email = data.get("mock_email")
    if mock_email is not None and (not isinstance(mock_email, str) or not mock_email.strip()):
        raise ConfigError(f"{context}.mock_email must be a non-empty string when provided")

    timezone_name = data.get("timezone")
    if timezone_name is None:
        timezone_name = defaults.timezone
    if timezone_name is None:
        raise ConfigError(f"{context}.timezone is required when defaults.timezone is absent")
    if not isinstance(timezone_name, str) or not timezone_name.strip():
        raise ConfigError(f"{context}.timezone must be a non-empty string")
    timezone_name = timezone_name.strip()
    timezone = _parse_timezone(timezone_name, context)

    include_merges = data.get("include_merges", defaults.include_merges)
    if not isinstance(include_merges, bool):
        raise ConfigError(f"{context}.include_merges must be a boolean")

    if "start" not in data or "end" not in data:
        raise ConfigError(f"{context}.start and {context}.end are required")

    start = _parse_datetime(data["start"], timezone, f"{context}.start", is_end=False)
    end = _parse_datetime(data["end"], timezone, f"{context}.end", is_end=True)

    if start > end:
        raise ConfigError(f"{context}.start must be before or equal to {context}.end")

    return RepoConfig(
        name=name,
        slug=slug,
        path=path,
        branch=branch,
        source_emails=source_emails,
        mock_email=mock_email.strip() if isinstance(mock_email, str) else None,
        timezone=timezone_name,
        start=start,
        end=end,
        include_merges=include_merges,
    )


def load_config(config_path: Path) -> AppConfig:
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"Config file not found: {config_path}") from exc

    data = _require_mapping(raw, "config")
    version = data.get("version")
    if version != 1:
        raise ConfigError("config.version must be 1")

    defaults = _parse_defaults(data.get("defaults"))

    raw_repos = data.get("repos")
    if not isinstance(raw_repos, list) or not raw_repos:
        raise ConfigError("repos must be a non-empty list")

    repos = [_parse_repo(entry, defaults, index) for index, entry in enumerate(raw_repos)]

    slugs = [repo.slug for repo in repos]
    if len(slugs) != len(set(slugs)):
        raise ConfigError("repo slugs must be unique")

    return AppConfig(version=version, defaults=defaults, repos=repos)

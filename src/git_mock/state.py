from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path


STATE_FILE = ".git-mock-state.json"


class StateError(ValueError):
    pass


@dataclass
class RepoState:
    imported_shas: set[str]
    last_run_at: str | None


@dataclass
class ImportState:
    repos: dict[str, RepoState]


def empty_state() -> ImportState:
    return ImportState(repos={})


def load_state(path: Path) -> ImportState:
    if not path.exists():
        return empty_state()

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise StateError(f"state file is invalid JSON: {path}") from exc

    if not isinstance(payload, dict) or payload.get("version") != 1:
        raise StateError(f"state file has unsupported format: {path}")

    raw_repos = payload.get("repos")
    if not isinstance(raw_repos, dict):
        raise StateError(f"state file field 'repos' must be a mapping: {path}")

    repos: dict[str, RepoState] = {}
    for slug, raw_repo_state in raw_repos.items():
        if not isinstance(slug, str) or not isinstance(raw_repo_state, dict):
            raise StateError(f"invalid repo entry in state file: {path}")
        raw_imported = raw_repo_state.get("imported_shas", [])
        if not isinstance(raw_imported, list) or not all(isinstance(item, str) for item in raw_imported):
            raise StateError(f"invalid imported_shas list for repo '{slug}'")

        last_run_at = raw_repo_state.get("last_run_at")
        if last_run_at is not None and not isinstance(last_run_at, str):
            raise StateError(f"invalid last_run_at for repo '{slug}'")

        repos[slug] = RepoState(imported_shas=set(raw_imported), last_run_at=last_run_at)

    return ImportState(repos=repos)


def save_state(path: Path, state: ImportState) -> None:
    serializable = {
        "version": 1,
        "repos": {
            slug: {
                "imported_shas": sorted(repo_state.imported_shas),
                "last_run_at": repo_state.last_run_at,
            }
            for slug, repo_state in sorted(state.repos.items(), key=lambda item: item[0])
        },
    }
    temp_path = path.with_suffix(path.suffix + ".tmp")
    temp_path.write_text(json.dumps(serializable, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temp_path.replace(path)


def has_sha(state: ImportState, repo_slug: str, sha: str) -> bool:
    repo_state = state.repos.get(repo_slug)
    if repo_state is None:
        return False
    return sha in repo_state.imported_shas


def mark_sha_imported(state: ImportState, repo_slug: str, sha: str) -> None:
    repo_state = state.repos.setdefault(repo_slug, RepoState(imported_shas=set(), last_run_at=None))
    repo_state.imported_shas.add(sha)
    repo_state.last_run_at = datetime.now(timezone.utc).isoformat()

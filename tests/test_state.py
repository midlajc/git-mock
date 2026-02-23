from __future__ import annotations

from pathlib import Path

import pytest

from git_mock.state import StateError, load_state


def test_load_state_rejects_corrupt_json(tmp_path: Path) -> None:
    state_path = tmp_path / ".git-mock-state.json"
    state_path.write_text("{not valid json", encoding="utf-8")

    with pytest.raises(StateError):
        load_state(state_path)

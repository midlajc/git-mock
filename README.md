# git-mock

`git-mock` replays commits from multiple local source repositories into a single mock repository so your GitHub contribution graph reflects your work history.

## Tooling
- Python package managed with `uv`
- Lockfile: `uv.lock`
- CLI entrypoint: `git-mock`

## Install deps
```bash
uv sync
```

## Commands
Validate config and source repositories:
```bash
uv run git-mock validate --config git-mock.yml --mock-repo /path/to/mock-repo
```

Import commits into the target mock repo branch:
```bash
uv run git-mock import --config git-mock.yml --mock-repo /path/to/mock-repo
```

Dry run without writing commits:
```bash
uv run git-mock import --config git-mock.yml --mock-repo /path/to/mock-repo --dry-run --verbose
```

## Behavior
- Reads local repo history from a configured branch.
- Filters commits by email (`author_or_committer`) and inclusive start/end dates per repo timezone.
- Includes merge commits by default.
- Replays one mock commit per source commit in global chronological order.
- Writes per-repo tracking files at `<repo-slug>.txt`.
- Stores dedupe state in `.git-mock-state.json`.
- Does not auto-push.

## Config
Use `examples/git-mock.example.yml` as a template.

Required per repo:
- `name`
- `slug`
- `path`
- `branch`
- `source_email` or `source_emails`
- `timezone` (or set `defaults.timezone`)
- `start`
- `end`

## Tests
```bash
uv run pytest
```

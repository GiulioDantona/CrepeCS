"""Read KEY=value lines from a local .env file into the environment (no extra dependency).

Used for ANTHROPIC_API_KEY on a pharmacy computer. The file is git-ignored and never
logged. Variables already set in the environment win over the file.
"""
from __future__ import annotations

import os
from pathlib import Path


def find_env_file(start: Path, levels: int = 5) -> Path | None:
    """The first .env in start or its parents (a git worktree finds the main checkout's file)."""
    for folder in [start, *start.parents][: levels + 1]:
        candidate = folder / ".env"
        if candidate.is_file():
            return candidate
    return None


def load_env_file(start: Path) -> Path | None:
    path = find_env_file(start)
    if path is None:
        return None
    # utf-8-sig: PowerShell's Out-File writes a byte order mark.
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip().strip('"').strip("'")
        if key and value and key not in os.environ:
            os.environ[key] = value
    return path

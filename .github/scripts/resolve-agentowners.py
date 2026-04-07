#!/usr/bin/env python3
"""Resolve changed files to their governing .agentowners/ directories.

For each changed file (read from stdin, one per line), walks up the
entire directory tree collecting ALL .agentowners/ directories found
along the way.  Every .agentowners/ in the ancestor chain spawns its
own review.  If no .agentowners/ exists for a file, no review runs.

Outputs a JSON array of unique .agentowners/ paths.

Usage:
    gh pr view 123 --json files --jq '.files[].path' | python3 resolve-agentowners.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def find_all_agentowners(filepath: str) -> list[str]:
    """Walk up from filepath collecting every .agentowners/ directory."""
    found: list[str] = []
    path = Path(filepath).parent
    while True:
        candidate = path / ".agentowners"
        if candidate.is_dir():
            found.append(str(candidate))
        if path == path.parent:
            break
        path = path.parent
    return found


def main() -> None:
    files = [line.strip() for line in sys.stdin if line.strip()]
    owners: set[str] = set()
    for f in files:
        owners.update(find_all_agentowners(f))
    print(json.dumps(sorted(owners)))


if __name__ == "__main__":
    main()

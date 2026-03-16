from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from metta.chatprop.config import ChatpropConfig


def archive_root(config: ChatpropConfig) -> Path:
    return config.state_dir.expanduser() / "archive"


def parse_archived_session_id(path: Path) -> str:
    stem = path.stem
    prefix, sep, suffix = stem.rpartition("-")
    if sep and suffix.isdigit() and prefix:
        return prefix
    return stem


def read_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from metta.chatprop.config import ChatpropConfig


def archive_root(config: ChatpropConfig) -> Path:
    return config.state_dir.expanduser() / "archive"


def parse_archived_session_id(path: Path) -> str:
    stem = path.stem
    prefix, sep, suffix = stem.rpartition("-")
    return prefix if sep and suffix.isdigit() and prefix else stem


def parse_utc_datetime(value: str | None) -> datetime | None:
    if value is None or not (normalized := value.strip()):
        return None
    if normalized.endswith("Z"):
        normalized = normalized.removesuffix("Z") + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    return parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)


def read_json_dict(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def format_utc_datetime(value: datetime) -> str:
    return value.astimezone(UTC).isoformat()


def write_json_text(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def iter_jsonl_dicts(path: Path, *, max_lines: int | None = None) -> Iterator[dict[str, Any]]:
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for index, raw_line in enumerate(handle, start=1):
            if max_lines is not None and index > max_lines:
                break
            line = raw_line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                yield payload

"""Shared CLI helpers for Overcooked audit and balance tools."""

from __future__ import annotations

import json
from pathlib import Path


def parse_csv(raw: str | None) -> list[str]:
    if raw is None:
        return []
    return [value.strip() for value in raw.split(",") if value.strip()]


def parse_int_csv(raw: str, *, field_name: str) -> list[int]:
    values = [int(value) for value in parse_csv(raw)]
    if not values:
        raise ValueError(f"{field_name} must contain at least one integer")
    return values


def write_json_output(path: str, payload: dict) -> None:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")

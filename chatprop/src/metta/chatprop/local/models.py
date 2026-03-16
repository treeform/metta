"""Shared models for chatprop collection and indexing."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

TranscriptSource = Literal["claude-code", "codex"]


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class TranscriptMetadata:
    session_id: str
    source: TranscriptSource
    started_at: str
    ended_at: str
    transcript_path: str
    size_bytes: int


@dataclass(frozen=True)
class ManifestEntry:
    source: TranscriptSource
    transcript_path: str
    mtime_ns: int
    size_bytes: int
    uploaded_at: str
    transcript_path_key: str


@dataclass(frozen=True)
class BranchIndex:
    updated_at: str
    branches: dict[str, list[str]]

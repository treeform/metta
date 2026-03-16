from __future__ import annotations

from pathlib import Path

from metta.trainingboard.models import ResearchPaperRecord


def load_normalized_records(cache_path: Path) -> list[ResearchPaperRecord]:
    if not cache_path.is_file():
        return []
    with cache_path.open(encoding="utf-8") as handle:
        return [ResearchPaperRecord.model_validate_json(line) for raw_line in handle if (line := raw_line.strip())]


def write_normalized_records(cache_path: Path, records: list[ResearchPaperRecord]) -> None:
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    with cache_path.open("w", encoding="utf-8") as handle:
        handle.writelines(f"{record.model_dump_json()}\n" for record in records)

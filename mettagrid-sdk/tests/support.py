from __future__ import annotations

from dataclasses import dataclass, field

from mettagrid_sdk.sdk import LogRecord, MemoryQuery, MemoryRecord, RetrievedMemoryRecord, ReviewTrigger


class MemoryStub:
    def __init__(
        self,
        *,
        records: list[MemoryRecord] | None = None,
        scratchpad: str = "",
    ) -> None:
        self._records = [] if records is None else records
        self._scratchpad = scratchpad

    def recent_records(self, limit: int = 10) -> list[MemoryRecord]:
        return self._records[:limit]

    def retrieve(self, query: MemoryQuery, limit: int = 10) -> list[RetrievedMemoryRecord]:
        del query
        if not self._records:
            return []
        return [
            RetrievedMemoryRecord(
                record=self._records[0],
                score=0.9,
                relevance_score=0.9,
                recency_score=0.0,
                importance_score=0.0,
            )
        ][:limit]

    def render_prompt_context(self, query: MemoryQuery, limit: int = 6) -> str:
        del query, limit
        return "=== RETRIEVED SEMANTIC MEMORY ===\n  - [event] step=None Picked up a heart."

    def read_scratchpad(self) -> str:
        return self._scratchpad

    def replace_scratchpad(self, text: str) -> None:
        self._scratchpad = text

    def append_scratchpad(self, text: str) -> None:
        self._scratchpad += text

    def get(self, key: str, default: object = None) -> object:
        del key
        return default

    def __contains__(self, key: object) -> bool:
        del key
        return False

    def __getitem__(self, key: str) -> object:
        raise KeyError(key)

    def __setitem__(self, key: str, value: object) -> None:
        del key, value


@dataclass
class RecordingLog:
    records: list[LogRecord] = field(default_factory=list)
    triggers: list[ReviewTrigger] = field(default_factory=list)

    def write(self, record: LogRecord) -> None:
        self.records.append(record)

    def register_review_trigger(self, trigger: ReviewTrigger) -> None:
        self.triggers.append(trigger)

    def request_review(self, request) -> None:
        del request


@dataclass
class PlanStub:
    text: str = "# Plan\n- Hold the east lane"

    def read_plan(self, max_chars: int = 4000) -> str:
        return self.text[-max_chars:]

    def replace_plan(self, text: str) -> None:
        self.text = text

    def append_plan(self, text: str) -> None:
        self.text += text

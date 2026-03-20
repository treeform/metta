from __future__ import annotations

from mettagrid_sdk.sdk import GridPosition
from pydantic import BaseModel, Field


class TacticalBelief(BaseModel):
    belief_type: str
    summary: str
    confidence: float
    evidence_ids: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    role_context: str | None = None
    importance: float = 0.0
    region_id: str | None = None
    location: GridPosition | None = None

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CheckpointInfo(BaseModel):
    path: str
    filename: str
    size: int
    modified: str
    checkpoint_info: dict[str, Any] = Field(default_factory=dict)
    model_info: dict[str, Any] | None = None
    config_info: str | None = None
    load_error: str | None = None


class CheckpointInfoError(BaseModel):
    error: str
    path: str

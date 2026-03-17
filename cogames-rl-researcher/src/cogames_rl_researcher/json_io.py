from __future__ import annotations

import json
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel

ModelT = TypeVar("ModelT", bound=BaseModel)


def read_json(path: Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def read_model(path: Path, model_type: type[ModelT]) -> ModelT:
    return model_type.model_validate(read_json(path))


def write_json(path: Path, payload: BaseModel | dict | list) -> None:
    data = _normalize_json_payload(payload)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _normalize_json_payload(payload: object) -> object:
    if isinstance(payload, BaseModel):
        return payload.model_dump(mode="json")
    if isinstance(payload, dict):
        return {key: _normalize_json_payload(value) for key, value in payload.items()}
    if isinstance(payload, list):
        return [_normalize_json_payload(value) for value in payload]
    return payload

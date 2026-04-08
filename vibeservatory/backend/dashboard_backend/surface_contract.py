from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, ValidationError

SURFACE_CONTRACT_PATH = Path(__file__).resolve().parents[2] / "iframe_surfaces.json"


class SurfaceContractEntry(BaseModel):
    name: str
    top_level_folder: str
    frontend_host_path: str
    backend_required_route: str


def load_surface_contract(contract_path: Path = SURFACE_CONTRACT_PATH) -> tuple[SurfaceContractEntry, ...]:
    payload = json.loads(contract_path.read_text(encoding="utf-8"))
    if not isinstance(payload, list):
        raise RuntimeError(f"Invalid iframe surface contract payload in {contract_path}")
    try:
        contract = tuple(SurfaceContractEntry.model_validate(entry) for entry in payload)
    except ValidationError as exc:
        raise RuntimeError(f"Invalid iframe surface contract payload in {contract_path}") from exc
    if not contract:
        raise RuntimeError(f"No surface entries found in {contract_path}")
    return contract


def required_route_paths(contract: tuple[SurfaceContractEntry, ...]) -> frozenset[str]:
    return frozenset(entry.backend_required_route for entry in contract)

"""Shared helpers for game recipe argument normalization and production gates."""

from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any, overload

from pydantic import BaseModel, Field


def parse_variants(variants: Sequence[str] | str | None) -> list[str]:
    if isinstance(variants, str):
        return [value.strip() for value in variants.split(",") if value.strip()]
    return list(variants) if variants else []


@overload
def resolve_num_agents(
    *,
    num_agents: int | None,
    cogs: int | None,
    default: int,
) -> int: ...


@overload
def resolve_num_agents(
    *,
    num_agents: int | None,
    cogs: int | None,
    default: None = None,
) -> int | None: ...


def resolve_num_agents(
    *,
    num_agents: int | None,
    cogs: int | None,
    default: int | None = None,
) -> int | None:
    if cogs is not None:
        return cogs
    if num_agents is not None:
        return num_agents
    return default


class ProductionGateCheck(BaseModel):
    name: str
    passed: bool
    detail: str | None = None
    value: float | int | str | bool | None = None
    min_value: float | None = None
    max_value: float | None = None


class ProductionGateReport(BaseModel):
    game: str
    production_ready: bool
    checks: list[ProductionGateCheck]
    failed_checks: list[str] = Field(default_factory=list)
    metrics: dict[str, Any] = Field(default_factory=dict)
    artifacts: dict[str, Any] = Field(default_factory=dict)


def production_gate_check(
    name: str,
    *,
    passed: bool,
    detail: str | None = None,
    value: float | int | str | bool | None = None,
    min_value: float | None = None,
    max_value: float | None = None,
) -> ProductionGateCheck:
    return ProductionGateCheck(
        name=name,
        passed=passed,
        detail=detail,
        value=value,
        min_value=min_value,
        max_value=max_value,
    )


def build_production_gate_report(
    game: str,
    checks: Sequence[ProductionGateCheck],
    *,
    metrics: dict[str, Any] | None = None,
    artifacts: dict[str, Any] | None = None,
) -> ProductionGateReport:
    check_list = list(checks)
    failed_checks = [check.name for check in check_list if not check.passed]
    return ProductionGateReport(
        game=game,
        production_ready=not failed_checks,
        checks=check_list,
        failed_checks=failed_checks,
        metrics=metrics or {},
        artifacts=artifacts or {},
    )


def write_production_gate_report(
    report: ProductionGateReport,
    *,
    output_json: str | None,
    print_json: bool,
) -> str:
    content = json.dumps(report.model_dump(), indent=2, sort_keys=True)
    if print_json:
        print(content)
    if output_json:
        output_path = Path(output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(content, encoding="utf-8")
    return content

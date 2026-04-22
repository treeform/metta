"""Shared CLI utilities for prune/delete workflows."""

from __future__ import annotations

from enum import Enum

import typer


class PruneMode(str, Enum):
    YES = "yes"
    NO = "no"
    ASK = "ask"


PRUNE_OPTION = typer.Option(
    PruneMode.ASK,
    "--prune",
    help="Delete managed monitors that are no longer defined in code (yes|no|ask).",
)


def should_delete_candidates(prune: PruneMode) -> bool | None:
    if prune is PruneMode.YES:
        return True
    if prune is PruneMode.NO:
        return False
    return None


def dry_run_prune_summary(prune: PruneMode, candidate_count: int) -> str:
    if candidate_count == 0:
        return f"Dry-run prune behavior: no candidates (prune={prune.value})."
    if prune is PruneMode.YES:
        return "Dry-run prune behavior: would delete these candidates (prune=yes)."
    if prune is PruneMode.NO:
        return "Dry-run prune behavior: would not delete these candidates (prune=no)."
    return "Dry-run prune behavior: would prompt before deleting these candidates (prune=ask)."

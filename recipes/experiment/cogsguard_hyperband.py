"""Hyperband sweeps for the Cogsguard recipe."""

from __future__ import annotations

import json
from typing import Sequence

import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import normalize_variant_names
from metta.sweep.core import SweepParameters as SP
from metta.sweep.core import make_hyperband_sweep
from recipes.experiment import cogsguard


def train_sweep(*args: object, **kwargs: object) -> tools.TrainTool:
    return cogsguard.train_sweep(*args, **kwargs)


def evaluate_stub(*args: object, **kwargs: object) -> tools.StubTool:
    return cogsguard.evaluate_stub(*args, **kwargs)


def _encode_variant_set(variants: Sequence[str] | str) -> str:
    return json.dumps(normalize_variant_names(variants), separators=(",", ":"))


def _search_space(
    variants: Sequence[str],
    *,
    search_variant_sets: Sequence[Sequence[str] | str] | None = None,
) -> dict[str, object]:
    base_search_space = cogsguard.sweep(
        "_cogsguard_hyperband_base",
        variants=variants,
        max_trials=1,
        num_parallel_trials=1,
    ).search_space
    if not isinstance(base_search_space, dict):
        raise TypeError("cogsguard.sweep() must produce a dict-based search space")

    parameters = dict(base_search_space)
    if search_variant_sets is None:
        return parameters

    choices = list(dict.fromkeys(_encode_variant_set(variant_set) for variant_set in search_variant_sets))
    if not choices:
        raise ValueError("search_variant_sets must contain at least one variant set")
    if "variants" not in parameters:
        raise ValueError("cogsguard sweep search space must include variants")

    parameters["variants"] = SP.categorical("variants", choices)["variants"]
    return parameters


def hyperband(
    sweep_name: str,
    variants: Sequence[str] = ("milestones", "credit", "penalize_vibe_change"),
    search_variant_sets: Sequence[Sequence[str] | str] | None = None,
    max_trials: int = 5,
    num_parallel_trials: int = 4,
    min_resource: int = 100_000_000,
    max_resource: int = 300_000_000,
    reduction_factor: int = 3,
) -> tools.SweepTool:
    return make_hyperband_sweep(
        name=sweep_name,
        recipe="recipes.experiment.cogsguard_hyperband",
        train_entrypoint="train_sweep",
        eval_entrypoint="evaluate_stub",
        metric_key="env_collective/cogs/aligned.junction.held",
        search_space=_search_space(variants, search_variant_sets=search_variant_sets),
        cost_key="metric/total_time",
        max_trials=max_trials,
        num_parallel_trials=num_parallel_trials,
        min_resource=min_resource,
        max_resource=max_resource,
        reduction_factor=reduction_factor,
    )

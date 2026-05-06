"""Statistics processing helpers and policy-evaluator logging."""

from collections import defaultdict
from typing import Any

import numpy as np
import torch

from metta.rl.training import Experience
from mettagrid.profiling.stopwatch import Stopwatch
from mettagrid.util.dict_utils import unroll_nested_dict
from pufferlib.stats import environment_stats_from_rollout_stats

_PER_AGENT_INFO_ROWS_KEY = "_per_agent_infos"


def accumulate_rollout_stats(
    raw_infos: list[dict[str, Any]],
    stats: dict[str, list[float | int | bool]],
) -> None:
    """Accumulate rollout statistics from info dictionaries."""
    infos: dict[str, list[float | int | bool]] = defaultdict(list)

    # Batch process info dictionaries
    for info_row in raw_infos:
        prepared_info = dict(info_row)
        prepared_info.pop("per_agent", None)

        per_agent_infos = prepared_info.pop(_PER_AGENT_INFO_ROWS_KEY, None)
        if per_agent_infos is not None and "agent" not in prepared_info:
            if isinstance(per_agent_infos, dict):
                ordered_keys = sorted(
                    per_agent_infos,
                    key=lambda key: ((0, int(key)) if isinstance(key, int) or str(key).isdigit() else (1, str(key))),
                )
                agent_rows = [per_agent_infos[key] for key in ordered_keys]
            else:
                agent_rows = per_agent_infos

            aggregated_agent_stats: dict[str, list[float | int | bool]] = defaultdict(list)
            for agent_row in agent_rows:
                for key, value in unroll_nested_dict(agent_row):
                    if torch.is_tensor(value):
                        if value.numel() != 1:
                            continue
                        value = value.detach().cpu().item()
                    elif isinstance(value, np.ndarray):
                        if value.size != 1 or value.dtype.kind not in "biufc":
                            continue
                        value = value.item()
                    elif isinstance(value, np.generic):
                        if value.dtype.kind not in "biufc":
                            continue
                        value = value.item()

                    if isinstance(value, (int, float, bool)):
                        aggregated_agent_stats[key].append(value)

            if aggregated_agent_stats:
                prepared_info["agent"] = {key: float(np.mean(values)) for key, values in aggregated_agent_stats.items()}

        for k, v in unroll_nested_dict(prepared_info):
            if torch.is_tensor(v):
                if v.numel() != 1:
                    continue
                v = v.detach().cpu().item()
            elif isinstance(v, np.ndarray):
                if v.size != 1 or v.dtype.kind not in "biufc":
                    continue
                v = v.item()
            elif isinstance(v, np.generic):
                if v.dtype.kind not in "biufc":
                    continue
                v = v.item()

            if isinstance(v, (int, float, bool)):
                infos[k].append(v)

    # Batch process stats
    for k, v in infos.items():
        stats.setdefault(k, []).extend(v)


def filter_movement_metrics(stats: dict[str, Any]) -> dict[str, Any]:
    """Filter verbose environment metrics while keeping core values."""
    filtered = {}

    # Core movement metrics we want to keep (without any suffix)
    # These will have the env_ prefix when passed to this function
    core_metrics = {
        "env_agent/movement.direction.up",
        "env_agent/movement.direction.down",
        "env_agent/movement.direction.left",
        "env_agent/movement.direction.right",
    }
    noisy_prefixes = (
        "env_reward_estimates/",
        "env_timing_per_epoch/",
        "env_timing_cumulative/",
    )

    for key, value in stats.items():
        if key.startswith("env_attributes/"):
            continue
        if key.startswith(noisy_prefixes):
            continue
        # Check if this is a core metric (exact match)
        if key in core_metrics:
            filtered[key] = value
        # Skip any movement metric with derived stats suffixes
        elif key.startswith("env_agent/movement"):
            continue
        # Keep all non-movement metrics
        else:
            filtered[key] = value

    return filtered


def process_training_stats(
    raw_stats: dict[str, list[float | int | bool]],
    losses_stats: dict[str, Any],
    experience: Experience,
) -> dict[str, Any]:
    """Process training statistics into a clean format."""
    # `accumulate_rollout_stats` is the normalization boundary: by the time
    # stats reach this point every value is a non-empty numeric sequence.
    mean_stats = {}
    for key, values in raw_stats.items():
        mean_stats[key] = np.mean(values)

    # Get loss and experience statistics
    experience_stats = experience.stats()

    # Calculate environment statistics
    environment_stats = environment_stats_from_rollout_stats(mean_stats)

    # Filter movement metrics to only keep core values
    environment_stats = filter_movement_metrics(environment_stats)

    # Calculate overview statistics
    overview = {}

    # Calculate average reward from environment stats
    if "rewards" in experience_stats:
        overview["reward"] = experience_stats["rewards"]

    return {
        "mean_stats": mean_stats,
        "losses_stats": losses_stats,
        "experience_stats": experience_stats,
        "environment_stats": environment_stats,
        "overview": overview,
    }


def compute_timing_stats(
    timer: Stopwatch,
    agent_step: int,
) -> dict[str, Any]:
    """Compute timing statistics from a Stopwatch timer."""
    elapsed_times = timer.get_all_elapsed()
    wall_time = timer.get_elapsed()
    train_time = elapsed_times.get("_rollout", 0) + elapsed_times.get("_train", 0)

    lap_times = timer.lap_all(agent_step, exclude_global=False)
    wall_time_for_lap = lap_times.pop("global", 0)

    epoch_steps = timer.get_lap_steps()
    if epoch_steps is None:
        epoch_steps = 0

    epoch_steps_per_second = epoch_steps / wall_time_for_lap if wall_time_for_lap > 0 else 0
    steps_per_second = timer.get_rate(agent_step) if wall_time > 0 else 0

    timing_stats = {
        **{
            f"timing_per_epoch/frac/{op}": lap_elapsed / wall_time_for_lap if wall_time_for_lap > 0 else 0
            for op, lap_elapsed in lap_times.items()
        },
        **{
            f"timing_per_epoch/msec/{op}": lap_elapsed * 1000 if wall_time_for_lap > 0 else 0
            for op, lap_elapsed in lap_times.items()
        },
        "timing_per_epoch/sps": epoch_steps_per_second,
        **{
            f"timing_cumulative/frac/{op}": elapsed / wall_time if wall_time > 0 else 0
            for op, elapsed in elapsed_times.items()
        },
        "timing_cumulative/sps": steps_per_second,
    }

    return {
        "lap_times": lap_times,
        "elapsed_times": elapsed_times,
        "wall_time": wall_time,
        "train_time": train_time,
        "wall_time_for_lap": wall_time_for_lap,
        "epoch_steps": epoch_steps,
        "epoch_steps_per_second": epoch_steps_per_second,
        "steps_per_second": steps_per_second,
        "timing_stats": timing_stats,
    }

"""Statistics processing helpers and policy-evaluator logging."""

import logging
from collections import defaultdict
from typing import Any

import numpy as np
import torch

from metta.rl.training import Experience
from mettagrid.profiling.stopwatch import Stopwatch
from mettagrid.util.dict_utils import unroll_nested_dict

logger = logging.getLogger(__name__)
_PER_AGENT_INFO_ROWS_KEY = "_per_agent_infos"


def _ordered_per_agent_info_rows(per_agent_infos: Any) -> list[dict[str, Any]]:
    if isinstance(per_agent_infos, list):
        return [row for row in per_agent_infos if isinstance(row, dict)]
    if isinstance(per_agent_infos, dict):

        def _sort_key(key: Any) -> tuple[int, int | str]:
            if isinstance(key, int):
                return (0, key)
            key_str = str(key)
            if key_str.isdigit():
                return (0, int(key_str))
            return (1, key_str)

        ordered_keys = sorted(per_agent_infos, key=_sort_key)
        return [row for key in ordered_keys if isinstance((row := per_agent_infos[key]), dict)]
    return []


def _with_aggregated_agent_step_info(info_row: dict[str, Any]) -> dict[str, Any]:
    prepared = dict(info_row)
    prepared.pop("per_agent", None)

    per_agent_infos = prepared.pop(_PER_AGENT_INFO_ROWS_KEY, None)
    if per_agent_infos is None or "agent" in prepared:
        return prepared

    aggregated_agent_stats: dict[str, list[float | int | bool]] = defaultdict(list)
    for agent_row in _ordered_per_agent_info_rows(per_agent_infos):
        for key, value in unroll_nested_dict(agent_row):
            scalar = _coerce_numeric_rollout_value(value)
            if scalar is None:
                continue
            aggregated_agent_stats[key].append(scalar)

    if aggregated_agent_stats:
        prepared["agent"] = {key: float(np.mean(values)) for key, values in aggregated_agent_stats.items()}
    return prepared


def _coerce_numeric_rollout_value(value: Any) -> float | int | bool | None:
    """Convert supported rollout info values to numeric scalars.

    The stats reporter only logs scalar metrics. Skip string payloads and
    higher-rank arrays from external env info rather than letting them crash
    the mean-reduction path later.
    """

    if torch.is_tensor(value):
        if value.numel() != 1:
            return None
        value = value.detach().cpu().item()
    elif isinstance(value, np.ndarray):
        if value.size != 1 or value.dtype.kind not in "biufc":
            return None
        value = value.item()
    elif isinstance(value, np.generic):
        if value.dtype.kind not in "biufc":
            return None
        value = value.item()

    if isinstance(value, (int, float, bool)):
        return value
    return None


def _safe_numeric_mean(values: Any) -> float | np.ndarray | None:
    """Compute a mean for numeric rollout stats, skipping unsupported types."""

    try:
        array = np.asarray(values)
    except (TypeError, ValueError):
        return None

    if array.dtype.kind not in "biufc":
        return None
    return np.mean(array)


def accumulate_rollout_stats(
    raw_infos: list,
    stats: dict[str, Any],
) -> None:
    """Accumulate rollout statistics from info dictionaries."""
    infos = defaultdict(list)

    # Batch process info dictionaries
    for i in raw_infos:
        if not isinstance(i, dict):
            continue
        prepared_info = _with_aggregated_agent_step_info(i)
        for k, v in unroll_nested_dict(prepared_info):
            scalar = _coerce_numeric_rollout_value(v)
            if scalar is None:
                continue
            infos[k].append(scalar)

    # Batch process stats
    for k, v in infos.items():
        if isinstance(v, np.ndarray):
            v = v.tolist()

        if isinstance(v, list):
            stats.setdefault(k, []).extend(v)
        else:
            if k not in stats:
                stats[k] = v
            else:
                try:
                    stats[k] += v
                except TypeError:
                    stats[k] = [stats[k], v]  # fallback: bundle as list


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
    raw_stats: dict[str, Any],
    losses_stats: dict[str, Any],
    experience: Experience,
) -> dict[str, Any]:
    """Process training statistics into a clean format."""
    # Convert supported numeric lists to means.
    mean_stats = {}
    for key, values in raw_stats.items():
        mean_value = _safe_numeric_mean(values)
        if mean_value is None:
            logger.debug("Skipping non-numeric rollout stat %s", key)
            continue
        mean_stats[key] = mean_value

    # Get loss and experience statistics
    experience_stats = experience.stats()

    # Calculate environment statistics
    environment_stats = {
        f"env_{k.split('/')[0]}/{'/'.join(k.split('/')[1:])}": v for k, v in mean_stats.items() if "/" in k
    }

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

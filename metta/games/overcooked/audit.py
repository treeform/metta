"""Headless audit runner for Overcooked scripted-policy mechanics coverage."""

from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import time
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Sequence

from metta.games.games import GAMES, make_game
from metta.games.overcooked.shipping import (
    compute_medal_name,
    compute_star_rating,
    evaluate_release_suite,
    evaluate_shipping_gates,
    get_release_scenarios,
    get_shipping_gate_profile,
)
from metta.games.overcooked.tooling import parse_csv, parse_int_csv, write_json_output
from metta.games.shipping_utils import percentile
from mettagrid.policy.loader import discover_and_register_policies
from mettagrid.runner.rollout import run_episode_local
from mettagrid.runner.types import PureSingleEpisodeResult
from mettagrid.simulator.replay_log_writer import EpisodeReplay
from mettagrid.util.uri_resolvers.schemes import policy_spec_from_uri


@dataclass
class EpisodeSummary:
    reward_sum: float
    steps: int
    elapsed_s: float
    orders_arrived: float
    orders_arrived_salad: float
    orders_arrived_soup: float
    orders_arrived_fries: float
    orders_served: float
    orders_served_salad: float
    orders_served_soup: float
    orders_served_fries: float
    orders_expired: float
    orders_expired_salad: float
    orders_expired_soup: float
    orders_expired_fries: float
    soups_ready: float
    soups_burned: float
    soups_started: float
    pots_cleared: float
    fries_ready: float
    fries_burned: float
    fries_started: float
    fryers_cleared: float
    plates_washed: float
    queue_samples: float
    queue_salad_depth_sum: float
    queue_soup_depth_sum: float
    queue_fries_depth_sum: float
    orders_active_sum: float
    action_timeouts: float = 0.0


@dataclass
class AggregateSummary:
    policy_uri: str
    variants: tuple[str, ...]
    episodes: int
    avg_reward_sum: float
    avg_steps: float
    avg_elapsed_s: float
    avg_steps_per_s: float
    avg_orders_arrived: float
    avg_orders_served: float
    avg_orders_expired: float
    avg_soups_ready: float
    avg_soups_burned: float
    avg_fries_ready: float
    avg_fries_burned: float
    avg_pending_orders: float
    avg_queue_salad_depth: float
    avg_queue_soup_depth: float
    avg_queue_fries_depth: float
    avg_action_timeouts: float = 0.0


@dataclass
class RolloutProfile:
    episodes_per_s: float
    elapsed_s_min: float
    elapsed_s_p50: float
    elapsed_s_p95: float
    elapsed_s_max: float
    steps_per_s_min: float
    steps_per_s_p50: float
    steps_per_s_p95: float
    steps_per_s_max: float


@dataclass
class MechanicsCoverage:
    profile_name: str
    completion_rate: float
    total_orders_served: float
    total_orders_served_salad: float
    total_orders_served_soup: float
    total_orders_served_fries: float
    total_soups_started: float
    total_fries_started: float
    total_plates_washed: float
    total_queue_samples: float
    total_action_timeouts: float
    recipe_types_served: int
    fries_path_touched: bool
    checks_total: int
    checks_passed: int
    score: float
    failures: tuple[str, ...]
    passed: bool


@dataclass
class LabelCount:
    label: str
    count: int


@dataclass
class TaskSegment:
    start_step: int
    end_step: int
    task: str
    steps: int


@dataclass
class AgentBehaviorSummary:
    agent_id: int
    role: str
    policy_name: str
    reward_sum: float
    orders_served: float
    orders_served_salad: float
    orders_served_soup: float
    orders_served_fries: float
    soups_started: float
    fries_started: float
    plates_washed: float
    top_tasks: list[LabelCount]
    top_actions: list[LabelCount]
    task_segments: list[TaskSegment]


@dataclass
class DetailedEpisodeReport:
    policy_uri: str
    variants: tuple[str, ...]
    seed: int
    num_agents: int
    max_steps: int
    elapsed_s: float
    steps_per_s: float
    reward_sum: float
    action_timeouts: float
    star_rating: int
    medal: str
    summary: EpisodeSummary
    agent_summaries: list[AgentBehaviorSummary]


MECHANICS_PROFILES: dict[str, tuple[str, ...]] = {
    "core": (
        "completion_rate",
        "no_action_timeouts",
        "served_orders",
        "multi_recipe_served",
        "hot_station_started",
        "plates_washed",
        "queue_instrumented",
    ),
    "full": (
        "completion_rate",
        "no_action_timeouts",
        "served_orders",
        "multi_recipe_served",
        "hot_station_started",
        "plates_washed",
        "queue_instrumented",
        "served_salad",
        "served_soup",
        "served_fries",
        "fries_path_touched",
    ),
}


def _episode_summary_from_results(results: PureSingleEpisodeResult, *, elapsed_s: float) -> EpisodeSummary:
    game_stats = results.stats["game"]
    total_reward = float(sum(results.rewards))
    agent_stats = results.stats["agent"]
    total_served = float(sum(agent_stat.get("orders_served", 0.0) for agent_stat in agent_stats))
    total_served_salad = float(sum(agent_stat.get("orders_served_salad", 0.0) for agent_stat in agent_stats))
    total_served_soup = float(sum(agent_stat.get("orders_served_soup", 0.0) for agent_stat in agent_stats))
    total_served_fries = float(sum(agent_stat.get("orders_served_fries", 0.0) for agent_stat in agent_stats))
    total_soups_started = float(sum(agent_stat.get("soups_started", 0.0) for agent_stat in agent_stats))
    total_fries_started = float(sum(agent_stat.get("fries_started", 0.0) for agent_stat in agent_stats))
    total_plates_washed = float(sum(agent_stat.get("plates_washed", 0.0) for agent_stat in agent_stats))
    total_pots_cleared = float(sum(agent_stat.get("pots_cleared", 0.0) for agent_stat in agent_stats))
    total_fryers_cleared = float(sum(agent_stat.get("fryers_cleared", 0.0) for agent_stat in agent_stats))

    return EpisodeSummary(
        reward_sum=total_reward,
        steps=results.steps,
        elapsed_s=elapsed_s,
        orders_arrived=float(game_stats.get("orders_arrived", 0.0)),
        orders_arrived_salad=float(game_stats.get("orders_arrived_salad", 0.0)),
        orders_arrived_soup=float(game_stats.get("orders_arrived_soup", 0.0)),
        orders_arrived_fries=float(game_stats.get("orders_arrived_fries", 0.0)),
        orders_served=total_served,
        orders_served_salad=float(game_stats.get("orders_served_salad", total_served_salad)),
        orders_served_soup=float(game_stats.get("orders_served_soup", total_served_soup)),
        orders_served_fries=float(game_stats.get("orders_served_fries", total_served_fries)),
        orders_expired=float(game_stats.get("orders_expired", 0.0)),
        orders_expired_salad=float(game_stats.get("orders_expired_salad", 0.0)),
        orders_expired_soup=float(game_stats.get("orders_expired_soup", 0.0)),
        orders_expired_fries=float(game_stats.get("orders_expired_fries", 0.0)),
        soups_ready=float(game_stats.get("soups_ready", 0.0)),
        soups_burned=float(game_stats.get("soups_burned", 0.0)),
        soups_started=float(game_stats.get("soups_started", total_soups_started)),
        pots_cleared=float(game_stats.get("pots_cleared", total_pots_cleared)),
        fries_ready=float(game_stats.get("fries_ready", 0.0)),
        fries_burned=float(game_stats.get("fries_burned", 0.0)),
        fries_started=float(game_stats.get("fries_started", total_fries_started)),
        fryers_cleared=float(game_stats.get("fryers_cleared", total_fryers_cleared)),
        plates_washed=float(game_stats.get("plates_washed", total_plates_washed)),
        queue_samples=float(game_stats.get("queue_samples", 0.0)),
        queue_salad_depth_sum=float(game_stats.get("queue_salad_depth_sum", 0.0)),
        queue_soup_depth_sum=float(game_stats.get("queue_soup_depth_sum", 0.0)),
        queue_fries_depth_sum=float(game_stats.get("queue_fries_depth_sum", 0.0)),
        orders_active_sum=float(game_stats.get("orders_active_sum", 0.0)),
        action_timeouts=float(sum(results.action_timeouts)),
    )


def _aggregate_runs(
    *,
    policy_uri: str,
    variants: Sequence[str] | None,
    runs: Sequence[EpisodeSummary],
) -> AggregateSummary:
    if not runs:
        raise ValueError("runs must not be empty")

    avg_elapsed_s = statistics.fmean(run.elapsed_s for run in runs)
    avg_steps = statistics.fmean(run.steps for run in runs)
    avg_queue_samples = max(statistics.fmean(run.queue_samples for run in runs), 1.0)
    avg_queue_salad_depth = statistics.fmean(run.queue_salad_depth_sum for run in runs) / avg_queue_samples
    avg_queue_soup_depth = statistics.fmean(run.queue_soup_depth_sum for run in runs) / avg_queue_samples
    avg_queue_fries_depth = statistics.fmean(run.queue_fries_depth_sum for run in runs) / avg_queue_samples
    avg_pending_orders = statistics.fmean(run.orders_active_sum for run in runs) / avg_queue_samples

    return AggregateSummary(
        policy_uri=policy_uri,
        variants=tuple(variants or []),
        episodes=len(runs),
        avg_reward_sum=statistics.fmean(run.reward_sum for run in runs),
        avg_steps=avg_steps,
        avg_elapsed_s=avg_elapsed_s,
        avg_steps_per_s=avg_steps / avg_elapsed_s if avg_elapsed_s > 0 else 0.0,
        avg_orders_arrived=statistics.fmean(run.orders_arrived for run in runs),
        avg_orders_served=statistics.fmean(run.orders_served for run in runs),
        avg_orders_expired=statistics.fmean(run.orders_expired for run in runs),
        avg_soups_ready=statistics.fmean(run.soups_ready for run in runs),
        avg_soups_burned=statistics.fmean(run.soups_burned for run in runs),
        avg_fries_ready=statistics.fmean(run.fries_ready for run in runs),
        avg_fries_burned=statistics.fmean(run.fries_burned for run in runs),
        avg_pending_orders=avg_pending_orders,
        avg_queue_salad_depth=avg_queue_salad_depth,
        avg_queue_soup_depth=avg_queue_soup_depth,
        avg_queue_fries_depth=avg_queue_fries_depth,
        avg_action_timeouts=statistics.fmean(run.action_timeouts for run in runs),
    )


def _run_episode_rollout(
    *,
    policy_uri: str,
    variants: Sequence[str] | None,
    max_steps: int,
    num_agents: int,
    seed: int,
    capture_replay: bool = False,
) -> tuple[PureSingleEpisodeResult, EpisodeReplay | None, float]:
    env = make_game(
        "overcooked",
        num_agents=num_agents,
        max_steps=max_steps,
        variants=list(variants) if variants else None,
    )
    policy_spec = policy_spec_from_uri(policy_uri, device="cpu")
    temp_dir: tempfile.TemporaryDirectory[str] | None = None
    replay_path: Path | None = None
    if capture_replay:
        temp_dir = tempfile.TemporaryDirectory(prefix="overcooked_audit_")
    try:
        if temp_dir is not None:
            replay_path = Path(temp_dir.name) / "episode.json.z"
        start = time.perf_counter()
        results, replay = run_episode_local(
            policy_specs=[policy_spec],
            assignments=[0] * env.game.num_agents,
            env=env,
            seed=seed,
            max_action_time_ms=10000,
            replay_path=replay_path,
        )
        elapsed_s = time.perf_counter() - start
        return results, replay, elapsed_s
    finally:
        if temp_dir is not None:
            temp_dir.cleanup()


def _expand_replay_series(series: object, *, steps: int, default: object) -> list[object]:
    if steps <= 0:
        return []
    if (
        isinstance(series, list)
        and series
        and isinstance(series[0], (list, tuple))
        and len(series[0]) == 2
        and isinstance(series[0][0], int)
    ):
        expanded = [default] * steps
        current = default
        change_idx = 0
        for step_idx in range(steps):
            while change_idx < len(series) and int(series[change_idx][0]) <= step_idx:
                current = series[change_idx][1]
                change_idx += 1
            expanded[step_idx] = current
        return expanded
    if series in (None, []):
        return [default] * steps
    return [series] * steps


def _find_agent_replay_object(replay_data: dict[str, Any], agent_id: int) -> dict[str, Any]:
    for obj in replay_data["objects"]:
        if obj.get("agent_id") == agent_id:
            return obj
    raise ValueError(f"Replay missing agent {agent_id}")


def _resolve_action_name(action_names: Sequence[str], action_id: object) -> str:
    if not isinstance(action_id, int):
        return "unknown"
    if 0 <= action_id < len(action_names):
        return action_names[action_id]
    return f"action_{action_id}"


def _task_label(policy_info: object, action_name: str) -> str:
    if isinstance(policy_info, dict):
        for key in ("current_task", "bubble_text"):
            value = policy_info.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    if action_name:
        return action_name
    return "unknown"


def _sorted_counts(counter: Counter[str]) -> list[LabelCount]:
    return [LabelCount(label=label, count=count) for label, count in counter.most_common()]


def _compress_task_segments(task_labels: Sequence[str]) -> list[TaskSegment]:
    if not task_labels:
        return []
    segments: list[TaskSegment] = []
    segment_start = 0
    current = task_labels[0]
    for step_idx in range(1, len(task_labels)):
        if task_labels[step_idx] == current:
            continue
        segments.append(
            TaskSegment(
                start_step=segment_start,
                end_step=step_idx - 1,
                task=current,
                steps=step_idx - segment_start,
            )
        )
        segment_start = step_idx
        current = task_labels[step_idx]
    segments.append(
        TaskSegment(
            start_step=segment_start,
            end_step=len(task_labels) - 1,
            task=current,
            steps=len(task_labels) - segment_start,
        )
    )
    return segments


def _build_agent_behavior_summary(
    *,
    replay_data: dict[str, Any],
    agent_id: int,
    reward_sum: float,
    agent_stats: dict[str, Any],
) -> AgentBehaviorSummary:
    steps = int(replay_data["max_steps"])
    action_names = replay_data["action_names"]
    agent_object = _find_agent_replay_object(replay_data, agent_id)
    policy_infos = _expand_replay_series(agent_object.get("policy_infos", []), steps=steps, default={})
    action_ids = _expand_replay_series(agent_object.get("action_id", 0), steps=steps, default=0)

    role = "unknown"
    policy_name = ""
    action_counter: Counter[str] = Counter()
    task_counter: Counter[str] = Counter()
    task_labels: list[str] = []

    for step_idx in range(steps):
        policy_info = policy_infos[step_idx] if isinstance(policy_infos[step_idx], dict) else {}
        if role == "unknown":
            role_value = policy_info.get("role")
            if isinstance(role_value, str) and role_value:
                role = role_value
        if not policy_name:
            policy_name_value = policy_info.get("policy_name")
            if isinstance(policy_name_value, str) and policy_name_value:
                policy_name = policy_name_value

        action_name = _resolve_action_name(action_names, action_ids[step_idx])
        action_counter[action_name] += 1
        task_label = _task_label(policy_info, action_name)
        task_counter[task_label] += 1
        task_labels.append(task_label)

    return AgentBehaviorSummary(
        agent_id=agent_id,
        role=role,
        policy_name=policy_name,
        reward_sum=reward_sum,
        orders_served=float(agent_stats.get("orders_served", 0.0)),
        orders_served_salad=float(agent_stats.get("orders_served_salad", 0.0)),
        orders_served_soup=float(agent_stats.get("orders_served_soup", 0.0)),
        orders_served_fries=float(agent_stats.get("orders_served_fries", 0.0)),
        soups_started=float(agent_stats.get("soups_started", 0.0)),
        fries_started=float(agent_stats.get("fries_started", 0.0)),
        plates_washed=float(agent_stats.get("plates_washed", 0.0)),
        top_tasks=_sorted_counts(task_counter),
        top_actions=_sorted_counts(action_counter),
        task_segments=_compress_task_segments(task_labels),
    )


def _profile_runs(runs: Sequence[EpisodeSummary]) -> RolloutProfile:
    if not runs:
        raise ValueError("runs must not be empty")
    elapsed = sorted(run.elapsed_s for run in runs)
    steps_per_s = sorted((run.steps / run.elapsed_s) if run.elapsed_s > 0 else 0.0 for run in runs)
    total_elapsed = sum(elapsed)
    return RolloutProfile(
        episodes_per_s=len(runs) / total_elapsed if total_elapsed > 0 else 0.0,
        elapsed_s_min=elapsed[0],
        elapsed_s_p50=percentile(elapsed, 0.50),
        elapsed_s_p95=percentile(elapsed, 0.95),
        elapsed_s_max=elapsed[-1],
        steps_per_s_min=steps_per_s[0],
        steps_per_s_p50=percentile(steps_per_s, 0.50),
        steps_per_s_p95=percentile(steps_per_s, 0.95),
        steps_per_s_max=steps_per_s[-1],
    )


def _compute_mechanics_coverage(
    *,
    runs: Sequence[EpisodeSummary],
    max_steps: int,
    profile_name: str,
    min_completion_rate: float,
    min_score: float,
) -> MechanicsCoverage:
    if not runs:
        raise ValueError("runs must not be empty")
    if profile_name not in MECHANICS_PROFILES:
        available = ", ".join(sorted(MECHANICS_PROFILES))
        raise ValueError(f"Unknown mechanics profile {profile_name!r}. Available: {available}")

    completion_rate = sum(1 for run in runs if run.steps >= max_steps) / len(runs)
    total_orders_served = sum(run.orders_served for run in runs)
    total_orders_served_salad = sum(run.orders_served_salad for run in runs)
    total_orders_served_soup = sum(run.orders_served_soup for run in runs)
    total_orders_served_fries = sum(run.orders_served_fries for run in runs)
    total_orders_arrived_fries = sum(run.orders_arrived_fries for run in runs)
    total_orders_expired_fries = sum(run.orders_expired_fries for run in runs)
    total_soups_started = sum(run.soups_started for run in runs)
    total_fries_started = sum(run.fries_started for run in runs)
    total_plates_washed = sum(run.plates_washed for run in runs)
    total_queue_samples = sum(run.queue_samples for run in runs)
    total_action_timeouts = sum(run.action_timeouts for run in runs)

    recipe_types_served = sum(
        1 for value in (total_orders_served_salad, total_orders_served_soup, total_orders_served_fries) if value > 0
    )
    fries_path_touched = total_orders_arrived_fries > 0 and (
        total_orders_served_fries > 0
        or total_fries_started > 0
        or total_orders_expired_fries < total_orders_arrived_fries
    )

    checks = {
        "completion_rate": completion_rate >= min_completion_rate,
        "no_action_timeouts": total_action_timeouts <= 0,
        "served_orders": total_orders_served > 0,
        "multi_recipe_served": recipe_types_served >= 2,
        "hot_station_started": (total_soups_started + total_fries_started) > 0,
        "plates_washed": total_plates_washed > 0,
        "queue_instrumented": total_queue_samples > 0,
        "served_salad": total_orders_served_salad > 0,
        "served_soup": total_orders_served_soup > 0,
        "served_fries": total_orders_served_fries > 0,
        "fries_path_touched": fries_path_touched,
    }
    profile_checks = MECHANICS_PROFILES[profile_name]
    failures = tuple(name for name in profile_checks if not checks[name])
    checks_total = len(profile_checks)
    checks_passed = checks_total - len(failures)
    score = checks_passed / checks_total if checks_total > 0 else 0.0
    passed = score >= min_score

    return MechanicsCoverage(
        profile_name=profile_name,
        completion_rate=completion_rate,
        total_orders_served=total_orders_served,
        total_orders_served_salad=total_orders_served_salad,
        total_orders_served_soup=total_orders_served_soup,
        total_orders_served_fries=total_orders_served_fries,
        total_soups_started=total_soups_started,
        total_fries_started=total_fries_started,
        total_plates_washed=total_plates_washed,
        total_queue_samples=total_queue_samples,
        total_action_timeouts=total_action_timeouts,
        recipe_types_served=recipe_types_served,
        fries_path_touched=fries_path_touched,
        checks_total=checks_total,
        checks_passed=checks_passed,
        score=score,
        failures=failures,
        passed=passed,
    )


def _run_episode(
    *,
    policy_uri: str,
    variants: Sequence[str] | None,
    max_steps: int,
    num_agents: int,
    seed: int,
) -> EpisodeSummary:
    results, _replay, elapsed_s = _run_episode_rollout(
        policy_uri=policy_uri,
        variants=variants,
        max_steps=max_steps,
        num_agents=num_agents,
        seed=seed,
        capture_replay=False,
    )
    return _episode_summary_from_results(results, elapsed_s=elapsed_s)


def run_detailed_episode(
    *,
    policy_uri: str,
    variants: Sequence[str] | None = None,
    max_steps: int,
    num_agents: int,
    seed: int,
) -> DetailedEpisodeReport:
    info = GAMES["overcooked"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    results, replay, elapsed_s = _run_episode_rollout(
        policy_uri=policy_uri,
        variants=variants,
        max_steps=max_steps,
        num_agents=num_agents,
        seed=seed,
        capture_replay=True,
    )
    if replay is None:
        raise ValueError("Detailed audit expected a replay but none was captured")

    summary = _episode_summary_from_results(results, elapsed_s=elapsed_s)
    single_summary = _aggregate_runs(policy_uri=policy_uri, variants=variants, runs=[summary])
    replay_data = replay.get_replay_data()
    agent_summaries = [
        _build_agent_behavior_summary(
            replay_data=replay_data,
            agent_id=agent_id,
            reward_sum=float(results.rewards[agent_id]),
            agent_stats=results.stats["agent"][agent_id],
        )
        for agent_id in range(num_agents)
    ]
    return DetailedEpisodeReport(
        policy_uri=policy_uri,
        variants=tuple(variants or []),
        seed=seed,
        num_agents=num_agents,
        max_steps=max_steps,
        elapsed_s=elapsed_s,
        steps_per_s=results.steps / elapsed_s if elapsed_s > 0 else 0.0,
        reward_sum=summary.reward_sum,
        action_timeouts=summary.action_timeouts,
        star_rating=compute_star_rating(single_summary),
        medal=compute_medal_name(single_summary),
        summary=summary,
        agent_summaries=agent_summaries,
    )


def run_audit_detailed(
    *,
    policy_uri: str,
    variants: Sequence[str] | None = None,
    episodes: int,
    max_steps: int,
    num_agents: int,
    seed: int,
) -> tuple[AggregateSummary, list[EpisodeSummary]]:
    info = GAMES["overcooked"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    runs = [
        _run_episode(
            policy_uri=policy_uri,
            variants=variants,
            max_steps=max_steps,
            num_agents=num_agents,
            seed=seed + idx,
        )
        for idx in range(episodes)
    ]
    return _aggregate_runs(policy_uri=policy_uri, variants=variants, runs=runs), runs


def run_audit(
    *,
    policy_uri: str,
    variants: Sequence[str] | None = None,
    episodes: int,
    max_steps: int,
    num_agents: int,
    seed: int,
) -> AggregateSummary:
    summary, _ = run_audit_detailed(
        policy_uri=policy_uri,
        variants=variants,
        episodes=episodes,
        max_steps=max_steps,
        num_agents=num_agents,
        seed=seed,
    )
    return summary


def _combine_summaries(
    *,
    policy_uri: str,
    variants: Sequence[str] | None,
    summaries: Sequence[AggregateSummary],
) -> AggregateSummary:
    if not summaries:
        raise ValueError("summaries must not be empty")

    return AggregateSummary(
        policy_uri=policy_uri,
        variants=tuple(variants or []),
        episodes=sum(summary.episodes for summary in summaries),
        avg_reward_sum=statistics.fmean(summary.avg_reward_sum for summary in summaries),
        avg_steps=statistics.fmean(summary.avg_steps for summary in summaries),
        avg_elapsed_s=statistics.fmean(summary.avg_elapsed_s for summary in summaries),
        avg_steps_per_s=statistics.fmean(summary.avg_steps_per_s for summary in summaries),
        avg_orders_arrived=statistics.fmean(summary.avg_orders_arrived for summary in summaries),
        avg_orders_served=statistics.fmean(summary.avg_orders_served for summary in summaries),
        avg_orders_expired=statistics.fmean(summary.avg_orders_expired for summary in summaries),
        avg_soups_ready=statistics.fmean(summary.avg_soups_ready for summary in summaries),
        avg_soups_burned=statistics.fmean(summary.avg_soups_burned for summary in summaries),
        avg_fries_ready=statistics.fmean(summary.avg_fries_ready for summary in summaries),
        avg_fries_burned=statistics.fmean(summary.avg_fries_burned for summary in summaries),
        avg_pending_orders=statistics.fmean(summary.avg_pending_orders for summary in summaries),
        avg_queue_salad_depth=statistics.fmean(summary.avg_queue_salad_depth for summary in summaries),
        avg_queue_soup_depth=statistics.fmean(summary.avg_queue_soup_depth for summary in summaries),
        avg_queue_fries_depth=statistics.fmean(summary.avg_queue_fries_depth for summary in summaries),
        avg_action_timeouts=statistics.fmean(summary.avg_action_timeouts for summary in summaries),
    )


def _print_summary(
    summary: AggregateSummary,
    *,
    profile: RolloutProfile | None = None,
    mechanics: MechanicsCoverage | None = None,
) -> None:
    print(f"policy_uri={summary.policy_uri}")
    print(f"variants={','.join(summary.variants) if summary.variants else 'default'}")
    print(f"episodes={summary.episodes}")
    print(f"avg_reward_sum={summary.avg_reward_sum:.3f}")
    print(f"avg_steps={summary.avg_steps:.1f}")
    print(f"avg_elapsed_s={summary.avg_elapsed_s:.3f}")
    print(f"avg_steps_per_s={summary.avg_steps_per_s:.1f}")
    print(f"avg_orders_arrived={summary.avg_orders_arrived:.2f}")
    print(f"avg_orders_served={summary.avg_orders_served:.2f}")
    print(f"avg_orders_expired={summary.avg_orders_expired:.2f}")
    print(f"avg_soups_ready={summary.avg_soups_ready:.2f}")
    print(f"avg_soups_burned={summary.avg_soups_burned:.2f}")
    print(f"avg_fries_ready={summary.avg_fries_ready:.2f}")
    print(f"avg_fries_burned={summary.avg_fries_burned:.2f}")
    print(f"avg_pending_orders={summary.avg_pending_orders:.2f}")
    print(f"avg_queue_salad_depth={summary.avg_queue_salad_depth:.2f}")
    print(f"avg_queue_soup_depth={summary.avg_queue_soup_depth:.2f}")
    print(f"avg_queue_fries_depth={summary.avg_queue_fries_depth:.2f}")
    print(f"avg_action_timeouts={summary.avg_action_timeouts:.2f}")
    print(f"star_rating={compute_star_rating(summary)}")
    print(f"medal={compute_medal_name(summary)}")
    if profile is not None:
        print(f"profile_episodes_per_s={profile.episodes_per_s:.2f}")
        print(f"profile_elapsed_s_min={profile.elapsed_s_min:.4f}")
        print(f"profile_elapsed_s_p50={profile.elapsed_s_p50:.4f}")
        print(f"profile_elapsed_s_p95={profile.elapsed_s_p95:.4f}")
        print(f"profile_elapsed_s_max={profile.elapsed_s_max:.4f}")
        print(f"profile_steps_per_s_min={profile.steps_per_s_min:.1f}")
        print(f"profile_steps_per_s_p50={profile.steps_per_s_p50:.1f}")
        print(f"profile_steps_per_s_p95={profile.steps_per_s_p95:.1f}")
        print(f"profile_steps_per_s_max={profile.steps_per_s_max:.1f}")
    if mechanics is not None:
        print(f"mechanics_profile={mechanics.profile_name}")
        print(f"completion_rate={mechanics.completion_rate:.2f}")
        print(f"recipe_types_served={mechanics.recipe_types_served}")
        print(f"total_orders_served={mechanics.total_orders_served:.1f}")
        print(f"total_orders_served_salad={mechanics.total_orders_served_salad:.1f}")
        print(f"total_orders_served_soup={mechanics.total_orders_served_soup:.1f}")
        print(f"total_orders_served_fries={mechanics.total_orders_served_fries:.1f}")
        print(f"total_soups_started={mechanics.total_soups_started:.1f}")
        print(f"total_fries_started={mechanics.total_fries_started:.1f}")
        print(f"total_plates_washed={mechanics.total_plates_washed:.1f}")
        print(f"total_action_timeouts={mechanics.total_action_timeouts:.1f}")
        print(f"mechanics_score={mechanics.score:.2f}")
        print(f"mechanics_checks={mechanics.checks_passed}/{mechanics.checks_total}")
        print(f"fries_path_touched={mechanics.fries_path_touched}")
        print(f"mechanics_passed={mechanics.passed}")


def _parse_seeds(raw: str) -> list[int]:
    return parse_int_csv(raw, field_name="release_seeds")


def _run_release_check(
    *,
    policy_uri: str,
    baseline_policy_uri: str,
    suite_name: str,
    seeds: list[int],
    episodes_per_seed: int,
    max_steps: int,
    num_agents: int,
    min_pass_rate: float,
) -> tuple[dict, bool]:
    scenarios = get_release_scenarios(suite_name)
    scenario_evaluations = []
    scenario_records: list[dict] = []

    for scenario in scenarios:
        scripted_runs = [
            run_audit(
                policy_uri=policy_uri,
                variants=scenario.variants,
                episodes=episodes_per_seed,
                max_steps=max_steps,
                num_agents=num_agents,
                seed=seed,
            )
            for seed in seeds
        ]
        baseline_runs = [
            run_audit(
                policy_uri=baseline_policy_uri,
                variants=scenario.variants,
                episodes=episodes_per_seed,
                max_steps=max_steps,
                num_agents=num_agents,
                seed=seed,
            )
            for seed in seeds
        ]
        scripted = _combine_summaries(policy_uri=policy_uri, variants=scenario.variants, summaries=scripted_runs)
        baseline = _combine_summaries(
            policy_uri=baseline_policy_uri,
            variants=scenario.variants,
            summaries=baseline_runs,
        )
        profile = get_shipping_gate_profile(scenario.profile_name)
        gate_evaluation = evaluate_shipping_gates(scripted=scripted, random_baseline=baseline, profile=profile)
        scenario_evaluations.append((scenario, gate_evaluation))
        scenario_records.append(
            {
                "scenario": asdict(scenario),
                "scripted_summary": asdict(scripted),
                "baseline_summary": asdict(baseline),
                "scripted_star_rating": compute_star_rating(scripted),
                "scripted_medal": compute_medal_name(scripted),
                "gate_evaluation": asdict(gate_evaluation),
                "passed": gate_evaluation.passed,
            }
        )

        print(f"release_scenario={scenario.name}")
        print(f"release_variants={','.join(scenario.variants) if scenario.variants else 'default'}")
        _print_summary(scripted)
        print(f"release_profile={profile.name}")
        print(f"release_scenario_passed={gate_evaluation.passed}")
        if gate_evaluation.failures:
            for failure in gate_evaluation.failures:
                print(f"release_scenario_failure={failure}")

    release_evaluation = evaluate_release_suite(
        suite_name=suite_name,
        scenario_evaluations=scenario_evaluations,
        min_pass_rate=min_pass_rate,
    )
    print(f"release_suite={release_evaluation.suite_name}")
    print(f"release_pass_rate={release_evaluation.pass_rate:.2f}")
    print(f"release_min_pass_rate={release_evaluation.min_pass_rate:.2f}")
    print(f"release_gate_passed={release_evaluation.passed}")
    if release_evaluation.failures:
        for failure in release_evaluation.failures:
            print(f"release_failure={failure}")
    payload = {
        "mode": "release",
        "suite_name": suite_name,
        "seeds": seeds,
        "episodes_per_seed": episodes_per_seed,
        "max_steps": max_steps,
        "num_agents": num_agents,
        "min_pass_rate": min_pass_rate,
        "scenarios": scenario_records,
        "release_evaluation": asdict(release_evaluation),
        "passed": release_evaluation.passed,
    }
    return payload, release_evaluation.passed


def _write_episode_jsonl(path: str, episodes: Sequence[EpisodeSummary]) -> None:
    with open(path, "w", encoding="utf-8") as handle:
        for episode in episodes:
            handle.write(json.dumps(asdict(episode), sort_keys=True))
            handle.write("\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run headless Overcooked policy audit rollouts.")
    parser.add_argument("--policy-uri", default=None)
    parser.add_argument("--variants", default=None)
    parser.add_argument("--episodes", type=int, default=3)
    parser.add_argument("--max-steps", type=int, default=300)
    parser.add_argument("--num-agents", type=int, default=1)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--enforce-gates", action="store_true")
    parser.add_argument("--gate-profile", default="default")
    parser.add_argument("--enforce-mechanics", action="store_true")
    parser.add_argument("--mechanics-profile", choices=sorted(MECHANICS_PROFILES), default="core")
    parser.add_argument("--min-completion-rate", type=float, default=1.0)
    parser.add_argument("--min-mechanics-score", type=float, default=1.0)
    parser.add_argument("--baseline-policy-uri", default="metta://policy/random")
    parser.add_argument("--release-check", action="store_true")
    parser.add_argument("--release-suite", default="default")
    parser.add_argument("--release-seeds", default="7,11,13")
    parser.add_argument("--release-episodes-per-seed", type=int, default=2)
    parser.add_argument("--release-min-pass-rate", type=float, default=1.0)
    parser.add_argument("--output-json", default=None)
    parser.add_argument("--episodes-jsonl", default=None)
    parser.add_argument("--detailed-episode-json", default=None)
    args = parser.parse_args()

    if not 0.0 <= args.min_completion_rate <= 1.0:
        raise ValueError("min-completion-rate must be in [0, 1]")
    if not 0.0 <= args.min_mechanics_score <= 1.0:
        raise ValueError("min-mechanics-score must be in [0, 1]")

    info = GAMES["overcooked"]
    for package_name in info["policy_packages"]:
        discover_and_register_policies(package_name)

    policy_uri = args.policy_uri or info["policy_uri"]
    variants = parse_csv(args.variants)

    if args.release_check:
        seeds = _parse_seeds(args.release_seeds)
        payload, passed = _run_release_check(
            policy_uri=policy_uri,
            baseline_policy_uri=args.baseline_policy_uri,
            suite_name=args.release_suite,
            seeds=seeds,
            episodes_per_seed=args.release_episodes_per_seed,
            max_steps=args.max_steps,
            num_agents=args.num_agents,
            min_pass_rate=args.release_min_pass_rate,
        )
        if args.output_json:
            write_json_output(args.output_json, payload)
        if not passed:
            raise SystemExit(1)
        return

    summary, episodes = run_audit_detailed(
        policy_uri=policy_uri,
        variants=variants,
        episodes=args.episodes,
        max_steps=args.max_steps,
        num_agents=args.num_agents,
        seed=args.seed,
    )
    rollout_profile = _profile_runs(episodes)
    mechanics_coverage = _compute_mechanics_coverage(
        runs=episodes,
        max_steps=args.max_steps,
        profile_name=args.mechanics_profile,
        min_completion_rate=args.min_completion_rate,
        min_score=args.min_mechanics_score,
    )
    _print_summary(summary, profile=rollout_profile, mechanics=mechanics_coverage)
    payload: dict = {
        "mode": "single",
        "summary": asdict(summary),
        "star_rating": compute_star_rating(summary),
        "medal": compute_medal_name(summary),
        "rollout_profile": asdict(rollout_profile),
        "mechanics_coverage": asdict(mechanics_coverage),
        "episodes": [asdict(episode) for episode in episodes] if args.episodes_jsonl else None,
    }
    failures: list[str] = []

    if args.enforce_gates:
        baseline_summary = run_audit(
            policy_uri=args.baseline_policy_uri,
            variants=variants,
            episodes=args.episodes,
            max_steps=args.max_steps,
            num_agents=args.num_agents,
            seed=args.seed,
        )
        profile = get_shipping_gate_profile(args.gate_profile)
        evaluation = evaluate_shipping_gates(
            scripted=summary,
            random_baseline=baseline_summary,
            profile=profile,
        )
        payload["baseline_summary"] = asdict(baseline_summary)
        payload["gate_profile"] = profile.name
        payload["gate_evaluation"] = asdict(evaluation)
        payload["passed"] = evaluation.passed
        print(f"shipping_gate_profile={evaluation.profile_name}")
        print(f"shipping_gate_star_rating={evaluation.star_rating}")
        print(f"shipping_gate_passed={evaluation.passed}")
        if evaluation.failures:
            for failure in evaluation.failures:
                print(f"shipping_gate_failure={failure}")
                failures.append(f"shipping_gate: {failure}")

    if args.enforce_mechanics:
        print(f"mechanics_profile={mechanics_coverage.profile_name}")
        print(f"mechanics_completion_rate={mechanics_coverage.completion_rate:.2f}")
        print(f"mechanics_score={mechanics_coverage.score:.2f}")
        print(f"mechanics_min_completion_rate={args.min_completion_rate:.2f}")
        print(f"mechanics_min_score={args.min_mechanics_score:.2f}")
        print(f"mechanics_enforced_passed={mechanics_coverage.passed}")
        if mechanics_coverage.failures:
            for failure in mechanics_coverage.failures:
                print(f"mechanics_failure={failure}")
                failures.append(f"mechanics: {failure}")

    payload["failures"] = failures
    payload["passed"] = not failures

    if args.output_json:
        write_json_output(args.output_json, payload)
    if args.episodes_jsonl:
        _write_episode_jsonl(args.episodes_jsonl, episodes)
    if args.detailed_episode_json:
        detailed_episode = run_detailed_episode(
            policy_uri=policy_uri,
            variants=variants,
            max_steps=args.max_steps,
            num_agents=args.num_agents,
            seed=args.seed,
        )
        write_json_output(args.detailed_episode_json, asdict(detailed_episode))
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

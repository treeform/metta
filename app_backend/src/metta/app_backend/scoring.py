# pyright: reportArgumentType=false, reportCallIssue=false, reportAttributeAccessIssue=false
# SQLModel type stubs cause false positives with SQLAlchemy column expressions

"""Assay scoring: compute axis scores from persisted episode metrics.

The scoring math mirrors cogames/diagnose.py (Stage 1 axis scoring).
We reimplement the ~40 lines of pure arithmetic here because app_backend
cannot import from cogames.
"""

from collections import defaultdict
from enum import Enum
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import SQLModel, col, select

from metta.app_backend.models.assay import AssayJob, AssayRun, AssayStatus
from metta.app_backend.models.episodes import Episode, EpisodeAgentMetric, EpisodeJob
from metta.app_backend.models.policies import PolicyVersion

# --- Enums & Models ---


class DiagnoseAxis(str, Enum):
    stability = "stability"
    efficiency = "efficiency"
    control = "control"


class MissionMetrics(SQLModel):
    reward_variance: float = 0.0
    non_zero_episode_pct: float = 0.0
    timeout_rate: float = 0.0
    mean_move_success: float = 0.0
    mean_action_failed: float = 0.0
    mean_stuck_steps: float = 0.0


class AxisScore(SQLModel):
    axis: DiagnoseAxis
    score: float  # 0-100
    derived_metrics: MissionMetrics


class AssayResultsResponse(SQLModel):
    status: AssayStatus
    missions: dict[str, MissionMetrics]
    axes: list[AxisScore]


# --- Pure scoring functions (mirrors diagnose.py:1317-1418) ---

_SCORING_METRICS = (
    "reward",
    "action_timeout",
    "action.move.success",
    "action.failed",
    "status.max_steps_without_motion",
)


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def _safe_mean(values: list[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _variance(values: list[float]) -> float:
    if len(values) <= 1:
        return 0.0
    mean = sum(values) / len(values)
    return sum((v - mean) ** 2 for v in values) / (len(values) - 1)


def _inverse_threshold_score(value: float, threshold: float) -> float:
    if threshold <= 0:
        return 0.0
    return _clamp01(1.0 - (value / threshold))


def _normalized_axis_score(axis: DiagnoseAxis, m: MissionMetrics) -> float:
    if axis == DiagnoseAxis.stability:
        components = [
            _inverse_threshold_score(m.reward_variance, threshold=1.0),
            _inverse_threshold_score(m.timeout_rate, threshold=0.05),
            _clamp01(m.non_zero_episode_pct / 100.0),
        ]
    elif axis == DiagnoseAxis.efficiency:
        components = [
            _clamp01(m.mean_move_success),
            _inverse_threshold_score(m.mean_stuck_steps, threshold=30.0),
            _clamp01(m.non_zero_episode_pct / 100.0),
        ]
    elif axis == DiagnoseAxis.control:
        components = [
            _inverse_threshold_score(m.mean_action_failed, threshold=0.2),
            _clamp01(m.mean_move_success),
            _inverse_threshold_score(m.timeout_rate, threshold=0.05),
        ]
    else:
        raise ValueError(f"Unsupported axis: {axis}")
    return round(_safe_mean(components) * 100.0, 2)


def _aggregate_metrics(metrics_list: list[MissionMetrics]) -> MissionMetrics:
    return MissionMetrics(
        reward_variance=_safe_mean([m.reward_variance for m in metrics_list]),
        non_zero_episode_pct=_safe_mean([m.non_zero_episode_pct for m in metrics_list]),
        timeout_rate=_safe_mean([m.timeout_rate for m in metrics_list]),
        mean_move_success=_safe_mean([m.mean_move_success for m in metrics_list]),
        mean_action_failed=_safe_mean([m.mean_action_failed for m in metrics_list]),
        mean_stuck_steps=_safe_mean([m.mean_stuck_steps for m in metrics_list]),
    )


def compute_axis_scores(missions: dict[str, MissionMetrics]) -> list[AxisScore]:
    all_metrics = list(missions.values())
    aggregated = _aggregate_metrics(all_metrics)
    return [
        AxisScore(axis=axis, score=_normalized_axis_score(axis, aggregated), derived_metrics=aggregated)
        for axis in (DiagnoseAxis.stability, DiagnoseAxis.efficiency, DiagnoseAxis.control)
    ]


# --- DB query ---


def _build_mission_metrics(
    rows: list[tuple[str, int, int, str, float]],
) -> dict[str, MissionMetrics]:
    """Build per-mission metrics from raw (mission_name, episode_internal_id, agent_id, metric_name, value) rows.

    Mirrors diagnose.py:mission_metrics_from_summary — computes the same 6 fields
    from per-agent per-episode data.
    """
    # Group: mission -> episode -> agent -> {metric: value}
    mission_episodes: dict[str, dict[int, dict[int, dict[str, float]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(dict))  # type: ignore[arg-type]
    )
    for mission_name, ep_id, agent_id, metric_name, value in rows:
        mission_episodes[mission_name][ep_id][agent_id][metric_name] = value

    result: dict[str, MissionMetrics] = {}
    for mission_name, episodes in mission_episodes.items():
        # Per-episode reward stats (reward_variance, non_zero_episode_pct use
        # per-episode mean reward, matching diagnose.py).
        ep_mean_rewards: list[float] = []
        # Flat agent-level accumulators — diagnose.py sums across all agents
        # in all episodes then divides by total agent count once.
        total_agents = 0
        sum_timeouts = 0.0
        sum_move_success = 0.0
        sum_action_failed = 0.0
        sum_stuck_steps = 0.0

        for _ep_id, agents in episodes.items():
            rewards = [m.get("reward", 0.0) for m in agents.values()]
            ep_mean_rewards.append(_safe_mean(rewards))
            total_agents += len(agents)
            for m in agents.values():
                sum_timeouts += m.get("action_timeout", 0.0)
                sum_move_success += m.get("action.move.success", 0.0)
                sum_action_failed += m.get("action.failed", 0.0)
                sum_stuck_steps += m.get("status.max_steps_without_motion", 0.0)

        n_episodes = len(episodes)
        agent_denom = max(total_agents, 1)

        result[mission_name] = MissionMetrics(
            reward_variance=_variance(ep_mean_rewards),
            non_zero_episode_pct=(
                sum(1 for r in ep_mean_rewards if r != 0.0) / n_episodes * 100.0 if n_episodes else 0.0
            ),
            timeout_rate=sum_timeouts / agent_denom,
            mean_move_success=sum_move_success / agent_denom,
            mean_action_failed=sum_action_failed / agent_denom,
            mean_stuck_steps=sum_stuck_steps / agent_denom,
        )

    return result


async def compute_assay_results(session: AsyncSession, run_id: UUID, status: AssayStatus) -> AssayResultsResponse:
    """Compute scoring results for a completed assay run.

    Joins assay_jobs -> episode_jobs -> episodes -> episode_agent_metrics
    to fetch raw per-agent per-episode metrics, then aggregates into
    per-mission metrics and axis scores.
    """
    # Resolve the assayed policy's internal_id so we only score metrics
    # recorded for that policy (not opponent/baseline agents).
    pv_internal_id_sq = (
        select(PolicyVersion.internal_id)
        .join(AssayRun, col(AssayRun.policy_version_id) == PolicyVersion.id)
        .where(col(AssayRun.id) == run_id)
        .scalar_subquery()
    )
    query = (
        select(
            col(AssayJob.mission_name).label("mission_name"),
            col(Episode.internal_id).label("episode_id"),
            col(EpisodeAgentMetric.agent_id).label("agent_id"),
            col(EpisodeAgentMetric.metric_name).label("metric_name"),
            col(EpisodeAgentMetric.value).label("value"),
        )
        .select_from(AssayJob)
        .join(EpisodeJob, AssayJob.job_id == EpisodeJob.job_id)
        .join(Episode, EpisodeJob.episode_id == Episode.id)
        .join(EpisodeAgentMetric, col(EpisodeAgentMetric.episode_internal_id) == Episode.internal_id)
        .where(col(AssayJob.assay_run_id) == run_id)
        .where(col(EpisodeAgentMetric.pv_internal_id) == pv_internal_id_sq)
        .where(col(EpisodeAgentMetric.metric_name).in_(_SCORING_METRICS))
    )
    rows = (await session.execute(query)).all()
    missions = _build_mission_metrics(
        [(r.mission_name, r.episode_id, r.agent_id, r.metric_name, r.value) for r in rows]
    )
    axes = compute_axis_scores(missions) if missions else []
    return AssayResultsResponse(status=status, missions=missions, axes=axes)

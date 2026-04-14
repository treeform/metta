"""Four-base Cogsguard training recipe optimized for large-batch throughput."""

from __future__ import annotations

from typing import Optional

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.game.teams.four_score import FourScoreVariant
from cogames.games.cogs_vs_clips.game.teams.team import TeamVariant
from cogames.games.cogs_vs_clips.missions.four_score import FourScoreMission
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum.curriculum import CurriculumAlgorithmConfig, CurriculumConfig, DiscreteRandomConfig
from metta.rl.training.teacher import TeacherConfig
from metta.sim.simulation_config import SimulationConfig
from mettagrid.config.mettagrid_config import MettaGridConfig
from recipes.experiment import cogsguard

DEFAULT_COGS_PER_TEAM = 8
DEFAULT_NUM_TEAMS = 4
DEFAULT_MAX_STEPS = 10000
DEFAULT_FORWARD_PASS_MINIBATCH_TARGET_SIZE = 32768
DEFAULT_MINIBATCH_SIZE = 131072
TEAM_NAMES = ("cogs_red", "cogs_blue", "cogs_green", "cogs_yellow")
FOUR_SCORE_HELD_AVG_METRIC = "env_game/four_score/aligned.junction.held.avg"
_BASE_HELD_METRICS = frozenset(
    {
        "env_game/cogs/aligned.junction.held",
        "env_game/clips/aligned.junction.held",
    }
)
_BASE_STEP_INFO_KEYS = tuple(key for key in cogsguard.LIVE_CVC_STEP_INFO_KEYS if key not in _BASE_HELD_METRICS)


def held_metrics(*, num_teams: int) -> tuple[str, ...]:
    return tuple(f"env_game/{team_name}/aligned.junction.held" for team_name in TEAM_NAMES[:num_teams])


def configure_training_metrics(tool: tools.TrainTool, *, num_teams: int) -> None:
    team_held_metrics = held_metrics(num_teams=num_teams)
    tool.training_env.step_info_keys = _BASE_STEP_INFO_KEYS + team_held_metrics + (FOUR_SCORE_HELD_AVG_METRIC,)
    tool.stats_reporter.default_zero_metrics = team_held_metrics + (FOUR_SCORE_HELD_AVG_METRIC,)
    tool.stats_reporter.progress_metric = FOUR_SCORE_HELD_AVG_METRIC
    tool.stats_reporter.progress_metric_label = "held_avg"


def make_env(
    *,
    cogs_per_team: int = DEFAULT_COGS_PER_TEAM,
    num_teams: int = DEFAULT_NUM_TEAMS,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> MettaGridConfig:
    total_agents = cogs_per_team * num_teams
    if not 1 <= num_teams <= len(TEAM_NAMES):
        raise ValueError(f"num_teams must be between 1 and {len(TEAM_NAMES)}")
    mission = FourScoreMission(
        num_agents=total_agents,
        num_cogs=total_agents,
        min_cogs=total_agents,
        max_cogs=total_agents,
        max_steps=max_steps,
    ).with_variants(
        [
            FourScoreVariant(num_teams=num_teams),
            TeamVariant(team_sizes={name: cogs_per_team for name in TEAM_NAMES[:num_teams]}),
        ]
    )
    return mission.make_env()


def make_curriculum(
    *,
    env: Optional[MettaGridConfig] = None,
    algorithm_config: Optional[CurriculumAlgorithmConfig] = None,
    cogs_per_team: int = DEFAULT_COGS_PER_TEAM,
    num_teams: int = DEFAULT_NUM_TEAMS,
    max_steps: int = DEFAULT_MAX_STEPS,
    seed_span: cc.Span | None = None,
) -> CurriculumConfig:
    algorithm_config = algorithm_config or DiscreteRandomConfig()
    env = env or make_env(cogs_per_team=cogs_per_team, num_teams=num_teams, max_steps=max_steps)
    task_generator = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(env))
    task_generator.add_bucket("game.map_builder.seed", [seed_span or cc.Span(0, 1_000_000)])
    return task_generator.to_curriculum(algorithm_config=algorithm_config)


def simulations(
    env: Optional[MettaGridConfig] = None,
    *,
    cogs_per_team: int = DEFAULT_COGS_PER_TEAM,
    num_teams: int = DEFAULT_NUM_TEAMS,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> list[SimulationConfig]:
    env = env or make_env(cogs_per_team=cogs_per_team, num_teams=num_teams, max_steps=max_steps)
    return [
        SimulationConfig(
            suite="cogsguard_four_score",
            name=f"four_score_{num_teams}t_{cogs_per_team}c",
            env=env,
        )
    ]


def train(
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
    cogs_per_team: int = DEFAULT_COGS_PER_TEAM,
    num_teams: int = DEFAULT_NUM_TEAMS,
    max_steps: int = DEFAULT_MAX_STEPS,
    seed_span: cc.Span | None = None,
    forward_pass_minibatch_target_size: int = DEFAULT_FORWARD_PASS_MINIBATCH_TARGET_SIZE,
    minibatch_size: int = DEFAULT_MINIBATCH_SIZE,
    **kwargs,
) -> tools.TrainTool:
    total_agents = cogs_per_team * num_teams
    env = make_env(cogs_per_team=cogs_per_team, num_teams=num_teams, max_steps=max_steps)
    curriculum = curriculum or make_curriculum(
        env=env,
        seed_span=seed_span,
    )
    tool = cogsguard.train(
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=teacher,
        num_agents=total_agents,
        max_steps=max_steps,
        **kwargs,
    )
    tool.training_env.forward_pass_minibatch_target_size = int(forward_pass_minibatch_target_size)
    tool.trainer.minibatch_size = int(minibatch_size)
    configure_training_metrics(tool, num_teams=num_teams)
    tool.evaluator.simulations = simulations(env=env, cogs_per_team=cogs_per_team, num_teams=num_teams)
    return tool

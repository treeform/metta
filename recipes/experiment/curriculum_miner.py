"""Cogsguard miner training with a learning-progress curriculum.

Used to verify that the curriculum system works end-to-end.
Slices over reward weights and max_steps so the algorithm has
something to differentiate tasks on.
"""

from __future__ import annotations

from typing import Optional

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.game.vibes import NoVibesVariant
from cogames.games.cogs_vs_clips.missions.arena import make_arena_map_builder
from cogames.games.cogs_vs_clips.missions.mission import CvCMission
from cogames.games.cogs_vs_clips.train.cvc_curriculum import split_variants
from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants
from metta.rl.curriculum.curriculum import CurriculumAlgorithmConfig, CurriculumConfig
from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from metta.sim.simulation_config import SimulationConfig
from mettagrid import MettaGridConfig


def mettagrid(
    num_agents: int = 8,
    max_steps: int = 2000,
) -> MettaGridConfig:
    mission = CvCMission(
        name="miner_curriculum",
        description="Cogsguard miner for curriculum testing",
        map_builder=make_arena_map_builder(num_agents),
        num_agents=num_agents,
        num_cogs=num_agents,
        min_cogs=num_agents,
        max_cogs=num_agents,
        max_steps=max_steps,
    ).with_variants([NoVibesVariant()])
    _, reward_variants = split_variants(["no_objective", "miner"])
    env = mission.make_env()
    if reward_variants:
        apply_reward_variants(env, variants=list(reward_variants))
    return env


def make_curriculum(
    env: Optional[MettaGridConfig] = None,
    algorithm_config: Optional[CurriculumAlgorithmConfig] = None,
) -> CurriculumConfig:
    env = env or mettagrid()

    tasks = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(env))
    tasks.add_bucket("game.map_builder.seed", [cc.Span(0, 1_000_000)])
    tasks.add_bucket("game.agent.rewards.ore_red.weight", [0.0, 0.5, 1.0])
    tasks.add_bucket("game.agent.rewards.battery_red.weight", [0.0, 0.5, 1.0])

    if algorithm_config is None:
        algorithm_config = LearningProgressConfig.default()

    return tasks.to_curriculum(algorithm_config=algorithm_config)


def simulations(env: Optional[MettaGridConfig] = None) -> list[SimulationConfig]:
    env = env or mettagrid()
    return [SimulationConfig(suite="curriculum_miner", name="eval", env=env)]


def train(
    curriculum: Optional[CurriculumConfig] = None,
    num_agents: int = 8,
    max_steps: int = 2000,
) -> tools.TrainTool:
    curriculum = curriculum or make_curriculum(mettagrid(num_agents=num_agents, max_steps=max_steps))
    return tools.TrainTool(
        training_env=TrainingEnvironmentConfig(curriculum=curriculum),
        evaluator=EvaluatorConfig(simulations=simulations()),
    )


def evaluate(policy_uris: list[str] | str) -> tools.EvaluateTool:
    if isinstance(policy_uris, str):
        policy_uris = [policy_uris]
    return tools.EvaluateTool(simulations=simulations(), policy_uris=policy_uris)

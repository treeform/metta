from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from cortex.cells import AGaLiTeCellConfig, AxonCellConfig
from cortex.rl.feature_extractors import TokenMLPFeatureExtractorConfig

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.evals.cognitive_substrate import CATEGORY_MISSIONS, EVAL_MISSIONS
from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from metta.rl.training.trajectory_isolation import TrajectoryIsolationConfig, TrajectoryIsolationSliceConfig
from metta.sim.simulation_config import SimulationConfig
from recipes.experiment._cognitive_substrate_recipe_utils import build_cognitive_substrate_losses
from recipes.experiment.architectures import get_architecture

CategoryName = Literal["memory", "exploration", "planning"]
BenchmarkVariantName = Literal[
    "default_policy",
    "cognitive_substrate",
    "no_intrinsic",
    "no_successor",
    "inner_steps_1",
]

DEFAULT_MISSION_NAME = "exploration_sparse_search_easy"
DEFAULT_TOTAL_TIMESTEPS = 50_000_000


def _shared_feature_extractor() -> TokenMLPFeatureExtractorConfig:
    return TokenMLPFeatureExtractorConfig(
        hidden_features=[96],
        output_dim=48,
        max_tokens=64,
    )


def _default_policy_architecture() -> DefaultPolicyConfig:
    return DefaultPolicyConfig(
        feature_extractor=_shared_feature_extractor(),
        actor_hidden=64,
        critic_hidden=64,
        cortex_num_layers=1,
    )


def _cognitive_substrate_architecture() -> CognitiveSubstratePolicyConfig:
    return CognitiveSubstratePolicyConfig(
        feature_extractor=TokenMLPFeatureExtractorConfig(
            hidden_features=[96],
            output_dim=24,
            max_tokens=64,
        ),
        actor_hidden=64,
        critic_hidden=64,
        latent_dim=40,
        predictive_hidden=96,
        predictive_horizon=3,
        action_embed_dim=8,
        phi_dim=40,
        sf_hidden=96,
        substrate_num_layers=2,
        substrate_num_inner_steps=2,
        substrate_periods=[1, 2],
        substrate_split_start_layer=1,
        substrate_cells=[AGaLiTeCellConfig(), AxonCellConfig()],
        substrate_compile=False,
    )


def _resolve_architecture(policy_architecture: PolicyArchitecture | str | None) -> PolicyArchitecture:
    if policy_architecture is None:
        return _default_policy_architecture()
    if isinstance(policy_architecture, str):
        if policy_architecture == "default_policy":
            return _default_policy_architecture()
        if policy_architecture == "cognitive_substrate":
            return _cognitive_substrate_architecture()
        return get_architecture(policy_architecture)
    return policy_architecture


def _benchmark_architecture(benchmark_variant: BenchmarkVariantName) -> PolicyArchitecture:
    if benchmark_variant == "default_policy":
        return _default_policy_architecture()
    if benchmark_variant == "cognitive_substrate":
        return _cognitive_substrate_architecture()
    if benchmark_variant == "no_intrinsic":
        return _cognitive_substrate_architecture().model_copy(update={"enable_intrinsic_reward": False})
    if benchmark_variant == "no_successor":
        return _cognitive_substrate_architecture().model_copy(
            update={
                "enable_successor": False,
                "enable_intrinsic_reward": False,
                "enable_sf_coupling": False,
            }
        )
    return _cognitive_substrate_architecture().model_copy(
        update={
            "substrate_num_inner_steps": 1,
            "substrate_periods": [1, 1],
        }
    )


def _resolved_missions(
    *,
    mission_name: str | None,
    category: CategoryName | None,
) -> list:
    if mission_name is not None and category is not None:
        raise ValueError("Provide either mission_name or category, not both")
    if mission_name is not None:
        for mission in EVAL_MISSIONS:
            if mission.name == mission_name:
                return [mission]
        available = ", ".join(sorted(m.name for m in EVAL_MISSIONS))
        raise ValueError(f"Unknown cognitive substrate mission {mission_name!r}. Available: {available}")
    if category is not None:
        return list(CATEGORY_MISSIONS[category])
    return list(EVAL_MISSIONS)


def _curriculum_for_missions(missions: Sequence) -> cc.CurriculumEnvConfig:
    if len(missions) == 1:
        return cc.env_curriculum(missions[0].make_env())
    return cc.CurriculumEnvConfig(
        task_generator=cc.merge([cc.single_task(mission.make_env()) for mission in missions]),
        num_active_tasks=len(missions),
    )


def _simulation_suite_name(category: CategoryName | None) -> str:
    if category is None:
        return "cognitive_substrate"
    return f"cognitive_substrate_{category}"


def _single_policy_trajectory_isolation(*, loss_names: Sequence[str]) -> TrajectoryIsolationConfig:
    return TrajectoryIsolationConfig(
        slices=[
            TrajectoryIsolationSliceConfig(
                name="default",
                env_ratio=1.0,
                policies=["learner0"],
                primary_policy="learner0",
                losses=list(loss_names),
            )
        ]
    )


def simulations(
    *,
    mission_name: str | None = None,
    category: CategoryName | None = None,
) -> list[SimulationConfig]:
    missions = _resolved_missions(mission_name=mission_name, category=category)
    suite = _simulation_suite_name(category)
    return [SimulationConfig(suite=suite, name=mission.name, env=mission.make_env()) for mission in missions]


def evaluate(
    policy_uris: list[str] | str,
    *,
    mission_name: str | None = None,
    category: CategoryName | None = None,
) -> tools.EvaluateTool:
    if isinstance(policy_uris, str):
        policy_uris = [policy_uris]
    return tools.EvaluateTool(
        simulations=simulations(mission_name=mission_name, category=category),
        policy_uris=policy_uris,
    )


def play(
    policy_uri: str | None = None,
    *,
    mission_name: str = DEFAULT_MISSION_NAME,
) -> tools.PlayTool:
    sim = simulations(mission_name=mission_name)[0]
    return tools.PlayTool(sim=sim, policy_uri=policy_uri)


def train(
    *,
    mission_name: str | None = None,
    category: CategoryName | None = None,
    benchmark_variant: BenchmarkVariantName | None = None,
    policy_architecture: PolicyArchitecture | str | None = None,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
) -> tools.TrainTool:
    if mission_name is None and category is None:
        mission_name = DEFAULT_MISSION_NAME
    if benchmark_variant is not None and policy_architecture is not None:
        raise ValueError("Provide either benchmark_variant or policy_architecture, not both")
    missions = _resolved_missions(mission_name=mission_name, category=category)
    architecture = (
        _benchmark_architecture(benchmark_variant)
        if benchmark_variant is not None
        else _resolve_architecture(policy_architecture)
    )
    trainer = TrainerConfig(
        total_timesteps=total_timesteps,
        batch_size=262_144,
        minibatch_size=16_384,
        bptt_horizon=128,
        update_epochs=2,
    )
    trainer.advantage.gamma = 0.99
    if isinstance(architecture, CognitiveSubstratePolicyConfig):
        trainer.losses = build_cognitive_substrate_losses(
            policy_architecture=architecture,
            predictive_loss_coef=1.0,
            successor_loss_coef=1.0,
            successor_td_coef=1.0,
            successor_reward_coef=1.0,
            intrinsic_beta_count=0.01,
            intrinsic_beta_delta=0.001,
            intrinsic_delta_clip=1.0,
            gamma=0.99,
        )

    return tools.TrainTool(
        trainer=trainer,
        training_env=TrainingEnvironmentConfig(curriculum=_curriculum_for_missions(missions)),
        evaluator=EvaluatorConfig(simulations=simulations(mission_name=mission_name, category=category)),
        policy_assets={"learner0": PolicyAssetConfig(architecture=architecture)},
        trajectory_isolation=_single_policy_trajectory_isolation(loss_names=trainer.losses.losses),
    )


def benchmark_train_tools(
    *,
    mission_name: str | None = None,
    category: CategoryName | None = None,
    total_timesteps: int = DEFAULT_TOTAL_TIMESTEPS,
) -> dict[str, tools.TrainTool]:
    return {
        "default_policy": train(
            mission_name=mission_name,
            category=category,
            benchmark_variant="default_policy",
            total_timesteps=total_timesteps,
        ),
        "cognitive_substrate": train(
            mission_name=mission_name,
            category=category,
            benchmark_variant="cognitive_substrate",
            total_timesteps=total_timesteps,
        ),
        "no_intrinsic": train(
            mission_name=mission_name,
            category=category,
            benchmark_variant="no_intrinsic",
            total_timesteps=total_timesteps,
        ),
        "no_successor": train(
            mission_name=mission_name,
            category=category,
            benchmark_variant="no_successor",
            total_timesteps=total_timesteps,
        ),
        "inner_steps_1": train(
            mission_name=mission_name,
            category=category,
            benchmark_variant="inner_steps_1",
            total_timesteps=total_timesteps,
        ),
    }


__all__ = [
    "DEFAULT_MISSION_NAME",
    "benchmark_train_tools",
    "evaluate",
    "play",
    "simulations",
    "train",
]

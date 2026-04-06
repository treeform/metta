"""Arena recipe with CMPO (Conservative Model-Based Policy Optimization)."""

from __future__ import annotations

import metta.tools as tools
from metta.agent.policies.default import DefaultPolicyConfig
from metta.rl.loss.cmpo import CMPOConfig
from metta.rl.loss.losses import LossesConfig
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import EvaluatorConfig, TrainingEnvironmentConfig
from recipes.experiment.arena import make_curriculum, simulations
from recipes.experiment.arena import train_shaped as base_train_shaped
from recipes.prod.arena_basic_easy_shaped import train as arena_basic_easy_shaped_train


def cmpo_losses() -> LossesConfig:
    losses = LossesConfig(losses={})
    losses.add_loss("cmpo", CMPOConfig())
    return losses


def train() -> tools.TrainTool:
    curriculum = make_curriculum()

    return tools.TrainTool(
        training_env=TrainingEnvironmentConfig(curriculum=curriculum),
        trainer=TrainerConfig(losses=cmpo_losses()),
        evaluator=EvaluatorConfig(simulations=simulations()),
        policy_assets={"learner0": PolicyAssetConfig(architecture=DefaultPolicyConfig())},
    )


def train_shaped(rewards: bool = True) -> tools.TrainTool:
    base_tool = base_train_shaped(rewards=rewards)
    return tools.TrainTool(
        training_env=base_tool.training_env,
        trainer=TrainerConfig(losses=cmpo_losses()),
        evaluator=base_tool.evaluator,
        policy_assets={"learner0": PolicyAssetConfig(architecture=DefaultPolicyConfig())},
    )


def basic_easy_shaped() -> tools.TrainTool:
    base_tool = arena_basic_easy_shaped_train()
    return tools.TrainTool(
        training_env=base_tool.training_env,
        trainer=TrainerConfig(losses=cmpo_losses()),
        evaluator=base_tool.evaluator,
        policy_assets={"learner0": PolicyAssetConfig(architecture=DefaultPolicyConfig())},
    )

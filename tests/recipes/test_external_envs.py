from __future__ import annotations

from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.rl.trainer_config import TrainerConfig
from metta.rl.training import TrainingEnvironmentConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cartpole, meltingpot, overcooked, popgym


def test_cartpole_recipe_uses_external_env_defaults() -> None:
    tool = cartpole.train()
    assert tool.training_env.external is not None
    default_training_env = TrainingEnvironmentConfig(source="external", external=tool.training_env.external)
    default_trainer = TrainerConfig()

    assert tool.training_env.source == "external"
    assert tool.training_env.external.env_id == "CartPole-v1"
    assert tool.training_env.async_factor == default_training_env.async_factor
    assert (
        tool.training_env.forward_pass_minibatch_target_size == default_training_env.forward_pass_minibatch_target_size
    )
    assert tool.training_env.auto_workers == default_training_env.auto_workers
    assert tool.trainer.batch_size == default_trainer.batch_size
    assert tool.trainer.minibatch_size == default_trainer.minibatch_size
    assert tool.trainer.bptt_horizon == default_trainer.bptt_horizon
    assert tool.stats_reporter.progress_metric == "overview/reward"
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultPolicyConfig)
    assert isinstance(architecture.feature_extractor, BoxMLPFeatureExtractorConfig)


def test_cartpole_recipe_forces_trainer_side_teacher_execution() -> None:
    teacher = TeacherConfig(
        policy_uri="metta://policy/random",
        mode="scripted.supervisor.mixed",
        execution="env_side",
    )

    tool = cartpole.train(teacher=teacher)

    assert tool.training_env.supervisor_policy_uri is None
    assert tool.training_env.cuda_teacher_policy_uri == "metta://policy/random"


def test_popgym_recipe_uses_factory_and_flatten_adapter() -> None:
    tool = popgym.train()

    assert tool.training_env.source == "external"
    assert tool.training_env.external is not None
    assert tool.training_env.external.factory_path == "metta.rl.public_envs.make_popgym_env"
    assert tool.training_env.external.kwargs["env_id"] == "popgym-CountRecallEasy-v0"
    assert tool.training_env.external.observation_adapter == "flatten"
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultPolicyConfig)
    assert architecture.pass_state_during_training is True


def test_popgym_battleship_recipe_enables_discrete_action_wrapper() -> None:
    tool = popgym.battleship()

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["env_id"] == "popgym-BattleshipEasy-v0"
    assert tool.training_env.external.kwargs["previous_action"] is True
    assert tool.training_env.external.kwargs["discrete_action"] is True


def test_meltingpot_recipe_uses_flatten_defaults() -> None:
    tool = meltingpot.train()

    assert tool.training_env.external is not None
    assert tool.training_env.external.factory_path == "metta.rl.public_envs.make_meltingpot_parallel_env"
    assert tool.training_env.external.observation_adapter == "flatten"
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultPolicyConfig)
    assert isinstance(architecture.feature_extractor, BoxMLPFeatureExtractorConfig)


def test_overcooked_recipe_uses_dedicated_factory() -> None:
    tool = overcooked.train()

    assert tool.training_env.external is not None
    assert tool.training_env.external.factory_path == "metta.rl.public_envs.make_overcooked_parallel_env"

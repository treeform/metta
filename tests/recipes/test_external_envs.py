from __future__ import annotations

import os

import pytest
from cortex.cells import sLSTMCellConfig
from cortex.rl.feature_extractors import BoxMLPFeatureExtractorConfig

from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.fabric import FabricPolicyConfig
from metta.perf.popgym_semantic_baseline import SemanticPopgymBaselineConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.external import cartpole, meltingpot, overcooked, popgym

pytestmark = pytest.mark.skipif(
    os.environ.get("CI", "").lower() == "true",
    reason="Optional external env recipe regression in CI",
)


def test_cartpole_recipe_uses_external_env_defaults() -> None:
    tool = cartpole.train()

    assert tool.training_env.source == "external"
    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == "external_envs.popgym.make_cartpole_puffer_env"
    assert tool.training_env.num_workers == 1
    assert tool.training_env.auto_workers is False
    assert tool.training_env.async_factor == 1
    assert tool.training_env.forward_pass_minibatch_target_size == 1280
    assert tool.trainer.total_timesteps == 15_000_000
    assert tool.trainer.batch_size == 81_920
    assert tool.trainer.minibatch_size == 81_920
    assert tool.trainer.bptt_horizon == 64
    assert tool.trainer.update_epochs == 2
    assert tool.trainer.optimizer.learning_rate == 0.001
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 1.0
    assert tool.stats_reporter.progress_metric == "overview/reward"
    tool.apply_defaults_and_mutations({"run": "local.test_cartpole"})
    assert tool.policy_assets["learner0"].optimizer is not None
    assert tool.policy_assets["learner0"].optimizer.learning_rate == 0.001
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultPolicyConfig)
    assert architecture.actor_hidden == 8
    assert architecture.critic_hidden == 16
    assert architecture.cortex_num_layers == 1
    assert architecture.cortex_cells == [sLSTMCellConfig()]
    assert isinstance(architecture.feature_extractor, BoxMLPFeatureExtractorConfig)
    assert architecture.feature_extractor.hidden_features == []
    assert architecture.feature_extractor.output_dim == 8


def test_cartpole_recipe_forces_trainer_side_teacher_execution() -> None:
    teacher = TeacherConfig(
        policy_uri="metta://policy/random",
        mode="scripted.supervisor.mixed",
        execution="env_side",
    )

    tool = cartpole.train(teacher=teacher)

    assert tool.training_env.supervisor_policy_uri is None
    assert tool.training_env.cuda_teacher_policy_uri == "metta://policy/random"


def test_cartpole_recipe_accepts_architecture_short_name() -> None:
    tool = cartpole.train(policy_architecture="fabric")
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, FabricPolicyConfig)


def test_popgym_recipe_uses_factory_and_flatten_adapter() -> None:
    tool = popgym.train()

    assert tool.training_env.source == "external"
    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == "external_envs.popgym.make_popgym_puffer_env"
    assert tool.training_env.external.kwargs["env_id"] == "popgym-VelocityOnlyCartpoleEasy-v0"
    assert tool.training_env.external.kwargs["antialias"] is False
    assert tool.training_env.external.kwargs["previous_action"] is False
    assert tool.training_env.external.kwargs["count_recall_fix_action_space"] is False
    assert tool.training_env.external.kwargs["count_recall_error_clamp"] is None
    assert tool.training_env.auto_workers is False
    assert tool.training_env.num_workers == 1
    assert tool.training_env.async_factor == 1
    assert tool.training_env.forward_pass_minibatch_target_size == popgym.PPO_FORWARD_PASS_MINIBATCH_TARGET_SIZE
    assert tool.trainer.total_timesteps == popgym.PPO_TOTAL_TIMESTEPS
    assert tool.trainer.batch_size == popgym.PPO_BATCH_SIZE
    assert tool.trainer.minibatch_size == popgym.PPO_MINIBATCH_SIZE
    assert tool.trainer.bptt_horizon == popgym.PPO_BPTT_HORIZON
    assert tool.trainer.update_epochs == popgym.PPO_UPDATE_EPOCHS
    assert tool.trainer.scale_batches_by_world_size is True
    assert tool.trainer.optimizer.type == "adam"
    assert tool.trainer.optimizer.learning_rate == 0.001
    assert tool.trainer.optimizer.weight_decay == 0.0
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 0.995
    assert tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled is False
    assert tool.evaluator.epoch_interval == popgym.POPGYM_END_ONLY_EPOCH_INTERVAL
    assert tool.evaluator.num_external_episodes == 8
    assert tool.checkpointer.epoch_interval == popgym.POPGYM_END_ONLY_EPOCH_INTERVAL
    assert len(tool.extra_components) == 1
    assert tool.extra_components[0].__class__.__name__ == "_PopgymFinalExternalEval"
    assert tool.stats_reporter.progress_metric == "overview/reward"
    tool.apply_defaults_and_mutations({"run": "local.test_popgym"})
    assert tool.policy_assets["learner0"].optimizer is not None
    assert tool.policy_assets["learner0"].optimizer.learning_rate == 0.001
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultPolicyConfig)
    assert isinstance(architecture.feature_extractor, BoxMLPFeatureExtractorConfig)
    assert architecture.feature_extractor.hidden_features == []
    assert architecture.feature_extractor.output_dim == 72
    assert architecture.actor_hidden == 144
    assert architecture.critic_hidden == 144
    assert architecture.cortex_num_layers == 1
    assert architecture.pass_state_during_training is True
    assert architecture.cortex_cells == [sLSTMCellConfig()]


def test_popgym_count_recall_recipe_keeps_count_recall_defaults() -> None:
    tool = popgym.count_recall()

    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == "external_envs.popgym.make_popgym_puffer_env"
    assert tool.training_env.external.kwargs["env_id"] == "popgym-CountRecallEasy-v0"
    assert tool.training_env.external.kwargs["antialias"] is False
    assert tool.training_env.external.kwargs["previous_action"] is False
    assert tool.training_env.external.kwargs["count_recall_fix_action_space"] is True
    assert tool.training_env.external.kwargs["count_recall_error_clamp"] == 4.0
    assert tool.training_env.auto_workers is False
    assert tool.training_env.num_workers == 1
    assert tool.training_env.forward_pass_minibatch_target_size == popgym.PPO_FORWARD_PASS_MINIBATCH_TARGET_SIZE
    assert tool.trainer.total_timesteps == popgym.PPO_TOTAL_TIMESTEPS
    assert tool.trainer.batch_size == popgym.PPO_BATCH_SIZE
    assert tool.trainer.minibatch_size == popgym.PPO_MINIBATCH_SIZE
    assert tool.trainer.bptt_horizon == popgym.PPO_BPTT_HORIZON
    assert tool.trainer.update_epochs == popgym.PPO_UPDATE_EPOCHS
    assert tool.trainer.scale_batches_by_world_size is True
    assert tool.trainer.optimizer.type == "adam"
    assert tool.trainer.optimizer.learning_rate == 0.001
    assert tool.trainer.optimizer.weight_decay == 0.0
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 0.995
    assert tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled is False
    assert tool.evaluator.epoch_interval == popgym.POPGYM_END_ONLY_EPOCH_INTERVAL
    assert tool.checkpointer.epoch_interval == popgym.POPGYM_END_ONLY_EPOCH_INTERVAL
    assert len(tool.extra_components) == 1
    assert tool.extra_components[0].__class__.__name__ == "_PopgymFinalExternalEval"
    assert tool.stats_reporter.progress_metric == "overview/reward"
    assert tool.stats_reporter.progress_metric_label is None
    assert isinstance(tool.policy_assets["learner0"].architecture, DefaultPolicyConfig)


def test_popgym_recipe_accepts_architecture_short_name() -> None:
    tool = popgym.train(policy_architecture="fabric")
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, FabricPolicyConfig)
    assert tool.trainer.optimizer.type == "adamw_schedulefree"
    assert tool.trainer.optimizer.weight_decay == 0.01
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 1.0
    assert tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled is True
    assert len(tool.extra_components) == 1
    assert tool.extra_components[0].__class__.__name__ == "_PopgymFinalExternalEval"


def test_popgym_recipe_accepts_fabric_matched_semantic_baseline() -> None:
    tool = popgym.train(policy_architecture=popgym.FABRIC_MATCHED_SEMANTIC_BASELINE)
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, SemanticPopgymBaselineConfig)
    assert architecture.multiscale_stack_cfg.num_inner_steps == FabricPolicyConfig().fabric.default_k
    assert tool.trainer.optimizer.type == "adam"
    assert tool.trainer.optimizer.weight_decay == 0.0
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 0.995
    assert tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled is False


def test_popgym_battleship_recipe_enables_discrete_action_wrapper() -> None:
    tool = popgym.battleship()

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["env_id"] == "popgym-BattleshipEasy-v0"
    assert tool.training_env.external.kwargs["antialias"] is False
    assert tool.training_env.external.kwargs["previous_action"] is True
    assert tool.training_env.external.kwargs["discrete_action"] is True
    assert tool.training_env.external.kwargs["count_recall_fix_action_space"] is False
    assert tool.training_env.external.kwargs["count_recall_error_clamp"] is None


def test_popgym_repeat_previous_recipe_enables_history_wrappers() -> None:
    tool = popgym.train(env_id="popgym-RepeatPreviousEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["antialias"] is True
    assert tool.training_env.external.kwargs["previous_action"] is True


def test_popgym_repeat_first_recipe_enables_antialias_only() -> None:
    tool = popgym.train(env_id="popgym-RepeatFirstEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["antialias"] is True
    assert tool.training_env.external.kwargs["previous_action"] is False


def test_popgym_position_only_cartpole_enables_previous_action() -> None:
    tool = popgym.train(env_id="popgym-PositionOnlyCartPoleEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["antialias"] is False
    assert tool.training_env.external.kwargs["previous_action"] is True


def test_popgym_velocity_only_cartpole_uses_puffer_style_ppo_defaults() -> None:
    tool = popgym.train(env_id="popgym-VelocityOnlyCartpoleEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["antialias"] is False
    assert tool.training_env.external.kwargs["previous_action"] is False
    assert tool.trainer.optimizer.type == "adam"
    assert tool.trainer.optimizer.learning_rate == 0.001
    assert tool.trainer.optimizer.weight_decay == 0.0
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 0.995
    assert tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled is False


def test_popgym_noisy_position_only_cartpole_enables_previous_action() -> None:
    tool = popgym.train(env_id="popgym-NoisyPositionOnlyCartPoleEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["antialias"] is False
    assert tool.training_env.external.kwargs["previous_action"] is True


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

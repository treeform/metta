from __future__ import annotations

from metta.agent.policies.cognitive_substrate import CognitiveSubstratePolicyConfig
from recipes.experiment import cognitive_substrate
from recipes.external import popgym as external_popgym


def test_cognitive_substrate_recipe_supports_cartpole_defaults() -> None:
    tool = cognitive_substrate.train(env_id="CartPole-v1")

    assert tool.training_env.external is not None
    assert tool.training_env.external.env_id == "CartPole-v1"
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, CognitiveSubstratePolicyConfig)
    assert list(tool.trainer.losses.loss_configs) == [
        "cognitive_substrate_successor_features",
        "ppo_critic",
        "ppo_actor",
        "cognitive_substrate_predictive",
    ]


def test_cognitive_substrate_recipe_supports_popgym_defaults() -> None:
    tool = cognitive_substrate.train()

    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == "external_envs.popgym.make_popgym_puffer_env"
    assert tool.training_env.external.kwargs["env_id"] == "popgym-VelocityOnlyCartpoleEasy-v0"
    assert tool.training_env.auto_workers is False
    assert tool.training_env.num_workers == 1
    assert tool.training_env.async_factor == 1
    assert (
        tool.training_env.forward_pass_minibatch_target_size == external_popgym.PPO_FORWARD_PASS_MINIBATCH_TARGET_SIZE
    )
    assert tool.trainer.total_timesteps == external_popgym.PPO_TOTAL_TIMESTEPS
    assert tool.trainer.batch_size == external_popgym.PPO_BATCH_SIZE
    assert tool.trainer.minibatch_size == external_popgym.PPO_MINIBATCH_SIZE
    assert tool.trainer.bptt_horizon == external_popgym.PPO_BPTT_HORIZON
    assert tool.trainer.update_epochs == external_popgym.PPO_UPDATE_EPOCHS
    assert tool.trainer.optimizer.learning_rate == 0.001
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, CognitiveSubstratePolicyConfig)
    assert architecture.pass_state_during_training is True
    assert architecture.substrate_num_layers == 2
    assert architecture.substrate_periods == [1, 2]


def test_cognitive_substrate_recipe_infers_battleship_wrappers() -> None:
    tool = cognitive_substrate.train(env_id="popgym-BattleshipEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["env_id"] == "popgym-BattleshipEasy-v0"
    assert tool.training_env.external.kwargs["previous_action"] is True
    assert tool.training_env.external.kwargs["discrete_action"] is True


def test_cognitive_substrate_recipe_infers_count_recall_wrappers() -> None:
    tool = cognitive_substrate.train(env_id="popgym-CountRecallEasy-v0")

    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == "external_envs.popgym.make_popgym_puffer_env"
    assert tool.training_env.external.kwargs["env_id"] == "popgym-CountRecallEasy-v0"
    assert tool.training_env.external.kwargs["count_recall_fix_action_space"] is True
    assert tool.training_env.external.kwargs["count_recall_error_clamp"] == 4.0
    assert list(tool.trainer.losses.loss_configs) == [
        "cognitive_substrate_successor_features",
        "ppo_critic",
        "ppo_actor",
        "cognitive_substrate_predictive",
    ]


def test_cognitive_substrate_recipe_high_level_toggles_drive_loss_registration() -> None:
    architecture = CognitiveSubstratePolicyConfig(
        enable_predictive=False,
        enable_successor=False,
        enable_intrinsic_reward=False,
    )

    tool = cognitive_substrate.train(policy_architecture=architecture)

    assert list(tool.trainer.losses.loss_configs) == [
        "ppo_critic",
        "ppo_actor",
    ]


def test_cognitive_substrate_recipe_predictive_only_toggle_keeps_predictive_loss_only() -> None:
    architecture = CognitiveSubstratePolicyConfig(
        enable_predictive=True,
        enable_successor=False,
        enable_intrinsic_reward=False,
    )

    tool = cognitive_substrate.train(env_id="CartPole-v1", policy_architecture=architecture)

    assert list(tool.trainer.losses.loss_configs) == [
        "ppo_critic",
        "ppo_actor",
        "cognitive_substrate_predictive",
    ]


def test_cognitive_substrate_recipe_tiny_preset_uses_smaller_popgym_substrate() -> None:
    tool = cognitive_substrate.train(env_id="popgym-CountRecallEasy-v0", policy_preset="tiny")

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, CognitiveSubstratePolicyConfig)
    assert architecture.feature_extractor.output_dim == 8
    assert architecture.actor_hidden == 16
    assert architecture.critic_hidden == 16
    assert architecture.latent_dim == 8
    assert architecture.sf_hidden == 16


def test_cognitive_substrate_recipe_toggle_and_coef_surface_weakens_sf_only() -> None:
    tool = cognitive_substrate.train(
        env_id="popgym-CountRecallEasy-v0",
        enable_intrinsic_reward=False,
        successor_loss_coef=0.25,
    )

    sf_cfg = tool.trainer.losses.loss_configs["cognitive_substrate_successor_features"]
    predictive_cfg = tool.trainer.losses.loss_configs["cognitive_substrate_predictive"]

    assert sf_cfg.loss_coef == 0.25
    assert sf_cfg.intrinsic_enabled is False
    assert predictive_cfg.loss_coef == 1.0


def test_cognitive_substrate_recipe_toggle_and_coef_surface_weakens_predictive_only() -> None:
    tool = cognitive_substrate.train(
        env_id="popgym-CountRecallEasy-v0",
        enable_intrinsic_reward=False,
        predictive_loss_coef=0.25,
    )

    sf_cfg = tool.trainer.losses.loss_configs["cognitive_substrate_successor_features"]
    predictive_cfg = tool.trainer.losses.loss_configs["cognitive_substrate_predictive"]

    assert sf_cfg.loss_coef == 1.0
    assert sf_cfg.intrinsic_enabled is False
    assert predictive_cfg.loss_coef == 0.25


def test_cognitive_substrate_recipe_no_intrinsic_uses_high_level_toggle() -> None:
    tool = cognitive_substrate.train(enable_intrinsic_reward=False)

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, CognitiveSubstratePolicyConfig)
    assert architecture.enable_intrinsic_reward is False


def test_cognitive_substrate_recipe_rl_only_toggle_removes_box_losses() -> None:
    tool = cognitive_substrate.train(
        enable_predictive=False,
        enable_successor=False,
        enable_intrinsic_reward=False,
    )

    assert list(tool.trainer.losses.loss_configs) == [
        "ppo_critic",
        "ppo_actor",
    ]

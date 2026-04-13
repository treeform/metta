from __future__ import annotations

import pytest

from metta.agent.components.obs_shim import ObsShimBoxConfig
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.default_future_latent import DefaultFutureLatentConfig
from metta.rl.loss.future_latent_ema import FutureLatentEMALossConfig
from recipes.experiment import cogsguard as base_cogsguard
from recipes.experiment import cogsguard_future_latent


def test_train_can_enable_future_latent_aux_loss() -> None:
    tool = cogsguard_future_latent.train(
        future_latent_coef=0.2,
        future_latent_decay=0.8,
        future_latent_horizon=3,
        future_latent_hidden=96,
    )

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultFutureLatentConfig)
    assert architecture.future_latent_hidden == 96

    loss_cfg = tool.trainer.losses["future_latent_ema"]
    assert isinstance(loss_cfg, FutureLatentEMALossConfig)
    assert loss_cfg.loss_coef == pytest.approx(0.2)
    assert loss_cfg.ema_decay == pytest.approx(0.8)
    assert loss_cfg.prediction_horizon == 3

    for slice_cfg in tool.trajectory_isolation.slices:
        if slice_cfg.primary_policy == "learner0":
            assert "future_latent_ema" in slice_cfg.losses


@pytest.mark.parametrize("policy_architecture", [DefaultPolicyConfig(), DefaultFutureLatentConfig()])
def test_train_rebuilds_stale_future_latent_policy_components(policy_architecture) -> None:
    policy_architecture.components = [ObsShimBoxConfig(in_key="env_obs", out_key="obs_features_input")]

    tool = cogsguard_future_latent.train(
        policy_architecture=policy_architecture,
        future_latent_hidden=96,
    )

    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, DefaultFutureLatentConfig)
    assert architecture.future_latent_hidden == 96
    assert architecture.components == []


def test_reuses_canonical_cogsguard_runtime_entrypoints() -> None:
    assert cogsguard_future_latent.evaluate is base_cogsguard.evaluate
    assert cogsguard_future_latent.play is base_cogsguard.play
    assert cogsguard_future_latent.replay is base_cogsguard.replay

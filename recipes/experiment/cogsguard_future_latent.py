from __future__ import annotations

from typing import Any

import metta.tools as tools
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policies.default_future_latent import DefaultFutureLatentConfig
from metta.rl.loss.future_latent_ema import FutureLatentEMALossConfig
from recipes.experiment import cogsguard as base_cogsguard


def train(
    *,
    future_latent_coef: float = 1.0,
    future_latent_decay: float = 0.9,
    future_latent_horizon: int = 4,
    future_latent_hidden: int = 128,
    **kwargs: Any,
) -> tools.TrainTool:
    if future_latent_coef <= 0:
        raise ValueError("future_latent_coef must be > 0")
    if future_latent_horizon < 1:
        raise ValueError("future_latent_horizon must be >= 1")
    if future_latent_hidden < 1:
        raise ValueError("future_latent_hidden must be >= 1")

    tt = base_cogsguard.train(**kwargs)
    learner_asset = tt.policy_assets["learner0"]
    if isinstance(learner_asset.architecture, DefaultFutureLatentConfig):
        learner_asset.architecture = learner_asset.architecture.model_copy(
            update={"components": [], "future_latent_hidden": future_latent_hidden}
        )
    else:
        if not isinstance(learner_asset.architecture, DefaultPolicyConfig):
            raise ValueError(
                "future-latent Cogsguard requires the default Cortex policy family. "
                f"Got {type(learner_asset.architecture).__name__}."
            )
        payload = learner_asset.architecture.model_dump(mode="python")
        payload["components"] = []
        payload["future_latent_hidden"] = future_latent_hidden
        learner_asset.architecture = DefaultFutureLatentConfig.model_validate(payload)
    tt.trainer.losses.add_loss(
        "future_latent_ema",
        FutureLatentEMALossConfig(
            ema_decay=future_latent_decay,
            prediction_horizon=future_latent_horizon,
            loss_coef=future_latent_coef,
        ),
    )
    for slice_cfg in tt.trajectory_isolation.slices:
        if slice_cfg.primary_policy != "learner0" or "future_latent_ema" in slice_cfg.losses:
            continue
        if "ppo_critic" in slice_cfg.losses:
            insert_at = slice_cfg.losses.index("ppo_critic") + 1
        else:
            insert_at = len(slice_cfg.losses)
        slice_cfg.losses.insert(insert_at, "future_latent_ema")
    return tt


evaluate = base_cogsguard.evaluate
play = base_cogsguard.play
replay = base_cogsguard.replay

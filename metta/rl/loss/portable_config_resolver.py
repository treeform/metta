from __future__ import annotations

from typing import Any

from glp.core.loss import LossConfig as PortableLossConfig
from glp.ema import EMALossConfig as PortableEMALossConfig
from glp.ppo_actor import PPOActorLossConfig as PortablePPOActorLossConfig
from glp.ppo_critic import PPOCriticLossConfig as PortablePPOCriticLossConfig

from metta.rl.loss.loss import Loss
from metta.rl.training import ComponentContext


def resolve_portable_cfg(
    *,
    base_cfg: PortableLossConfig,
    loss: Loss,
    context: ComponentContext | None,
) -> PortableLossConfig:
    metta_cfg = loss.cfg

    if isinstance(base_cfg, PortablePPOActorLossConfig):
        return base_cfg.model_copy(
            update={
                "clip_coef": float(metta_cfg.clip_coef),
                "ent_coef": float(metta_cfg.ent_coef),
                "loss_coef": float(metta_cfg.loss_coef),
            }
        )

    if isinstance(base_cfg, PortablePPOCriticLossConfig):
        advantage_cfg = None
        if context is None:
            advantage_cfg = None
        elif context.current_slice_cfg is not None:
            advantage_cfg = context.current_slice_cfg.advantage
        else:
            advantage_cfg = loss.trainer_cfg.advantage

        update: dict[str, Any] = {
            "vf_clip_coef": float(metta_cfg.vf_clip_coef),
            "vf_coef": float(metta_cfg.vf_coef),
            "aux_coef": float(metta_cfg.aux_coef),
            "beta": float(metta_cfg.beta),
            "rho_clip": float(metta_cfg.rho_clip),
        }
        if advantage_cfg is not None:
            reward_centering_cfg = advantage_cfg.reward_centering
            update.update(
                {
                    "gamma": float(advantage_cfg.gamma),
                    "gae_lambda": float(advantage_cfg.gae_lambda),
                    "vtrace_rho_clip": float(advantage_cfg.vtrace_rho_clip),
                    "vtrace_c_clip": float(advantage_cfg.vtrace_c_clip),
                    "reward_centering_enabled": bool(reward_centering_cfg.enabled),
                    "reward_centering_beta": float(reward_centering_cfg.beta),
                }
            )
        return base_cfg.model_copy(update=update)

    if isinstance(base_cfg, PortableEMALossConfig):
        return base_cfg.model_copy(
            update={
                "decay": float(metta_cfg.decay),
                "loss_coef": float(metta_cfg.loss_coef),
            }
        )

    return base_cfg.model_copy(deep=True)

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
    resolver = _PORTABLE_CFG_RESOLVERS.get(type(base_cfg))
    if resolver is None:
        return base_cfg.model_copy(deep=True)
    return resolver(base_cfg=base_cfg, loss=loss, context=context)


def _resolve_ppo_actor_cfg(
    *,
    base_cfg: PortablePPOActorLossConfig,
    loss: Loss,
    context: ComponentContext | None,
) -> PortablePPOActorLossConfig:
    _ = context
    metta_cfg = loss.cfg
    return base_cfg.model_copy(
        update={
            "clip_coef": float(metta_cfg.clip_coef),
            "ent_coef": float(metta_cfg.ent_coef),
            "loss_coef": float(metta_cfg.loss_coef),
        }
    )


def _resolve_ppo_critic_cfg(
    *,
    base_cfg: PortablePPOCriticLossConfig,
    loss: Loss,
    context: ComponentContext | None,
) -> PortablePPOCriticLossConfig:
    metta_cfg = loss.cfg
    advantage_cfg = _current_advantage_cfg(loss=loss, context=context)
    reward_centering_cfg = getattr(advantage_cfg, "reward_centering", None)
    return base_cfg.model_copy(
        update={
            "vf_clip_coef": float(metta_cfg.vf_clip_coef),
            "vf_coef": float(metta_cfg.vf_coef),
            "aux_coef": float(metta_cfg.aux_coef),
            "beta": float(metta_cfg.beta),
            "rho_clip": float(metta_cfg.rho_clip),
            "gamma": float(getattr(advantage_cfg, "gamma", 1.0)),
            "gae_lambda": float(getattr(advantage_cfg, "gae_lambda", 0.95)),
            "vtrace_rho_clip": float(getattr(advantage_cfg, "vtrace_rho_clip", 1.0)),
            "vtrace_c_clip": float(getattr(advantage_cfg, "vtrace_c_clip", 1.0)),
            "reward_centering_enabled": bool(getattr(reward_centering_cfg, "enabled", True)),
            "reward_centering_beta": float(getattr(reward_centering_cfg, "beta", 1e-3)),
        }
    )


def _resolve_ema_cfg(
    *,
    base_cfg: PortableEMALossConfig,
    loss: Loss,
    context: ComponentContext | None,
) -> PortableEMALossConfig:
    _ = context
    metta_cfg = loss.cfg
    return base_cfg.model_copy(
        update={
            "decay": float(metta_cfg.decay),
            "loss_coef": float(metta_cfg.loss_coef),
        }
    )


def _current_advantage_cfg(*, loss: Loss, context: ComponentContext | None) -> Any | None:
    if context is not None and context.current_slice_cfg is not None:
        return context.current_slice_cfg.advantage
    return getattr(loss.trainer_cfg, "advantage", None)


_PORTABLE_CFG_RESOLVERS: dict[type[PortableLossConfig], Any] = {
    PortablePPOActorLossConfig: _resolve_ppo_actor_cfg,
    PortablePPOCriticLossConfig: _resolve_ppo_critic_cfg,
    PortableEMALossConfig: _resolve_ema_cfg,
}

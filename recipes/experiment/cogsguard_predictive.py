from __future__ import annotations

from typing import Any, Literal, Optional, Sequence

import metta.tools as tools
from metta.agent.policies.default_future_attr_pred import DefaultFutureAttrPredConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.loss.ada_world import AdaWorldLossConfig
from metta.rl.loss.future_attribute_prediction import (
    FutureAttributePredictionLossConfig,
)
from metta.rl.loss.muesli import MuesliConfig
from metta.rl.loss.vic_rec_core import VICRecCoreLossConfig
from metta.rl.loss.world_model import WorldModelLossConfig
from metta.rl.training.teacher import TeacherConfig
from recipes.experiment import cogsguard as base_cogsguard

PredictiveMode = Literal["vic_rec_core", "world_model", "ada_world", "muesli", "fap"]

_COGSGUARD_MUESLI_PRIOR_FORWARD_MINIBATCH_SIZE = 4096


def _splice_between_critic_and_actor(loss_names: Sequence[str], inserted_loss: str) -> list[str]:
    ordered_losses = [name for name in loss_names if name != inserted_loss]
    if "ppo_critic" not in ordered_losses:
        return [*ordered_losses, inserted_loss]
    if "ppo_actor" not in ordered_losses:
        critic_idx = ordered_losses.index("ppo_critic")
        return [
            *ordered_losses[: critic_idx + 1],
            inserted_loss,
            *ordered_losses[critic_idx + 1 :],
        ]

    critic_idx = ordered_losses.index("ppo_critic")
    actor_idx = ordered_losses.index("ppo_actor")
    ppo_start = min(critic_idx, actor_idx)
    ppo_end = max(critic_idx, actor_idx)
    middle_losses = [
        name for name in ordered_losses[ppo_start : ppo_end + 1] if name not in {"ppo_critic", "ppo_actor"}
    ]
    return [
        *ordered_losses[:ppo_start],
        "ppo_critic",
        inserted_loss,
        "ppo_actor",
        *middle_losses,
        *ordered_losses[ppo_end + 1 :],
    ]


def _splice_requires_both_ppo_losses(loss_names: Sequence[str], inserted_loss: str) -> list[str]:
    ordered_losses = [name for name in loss_names if name != inserted_loss]
    if "ppo_critic" not in ordered_losses or "ppo_actor" not in ordered_losses:
        return ordered_losses

    critic_idx = ordered_losses.index("ppo_critic")
    actor_idx = ordered_losses.index("ppo_actor")
    ppo_start = min(critic_idx, actor_idx)
    ppo_end = max(critic_idx, actor_idx)
    middle_losses = [
        name for name in ordered_losses[ppo_start : ppo_end + 1] if name not in {"ppo_critic", "ppo_actor"}
    ]
    return [
        *ordered_losses[:ppo_start],
        "ppo_critic",
        inserted_loss,
        "ppo_actor",
        *middle_losses,
        *ordered_losses[ppo_end + 1 :],
    ]


def _splice_future_attr_pred(loss_names: Sequence[str]) -> list[str]:
    ordered_losses = [name for name in loss_names if name != "future_attr_pred"]
    if "ppo_critic" not in ordered_losses or "ppo_actor" not in ordered_losses:
        return ordered_losses + ["future_attr_pred"]

    critic_idx = ordered_losses.index("ppo_critic")
    actor_idx = ordered_losses.index("ppo_actor")
    ppo_start = min(critic_idx, actor_idx)
    remaining_losses = [name for name in ordered_losses[ppo_start:] if name not in {"ppo_critic", "ppo_actor"}]
    return [
        *ordered_losses[:ppo_start],
        "ppo_critic",
        "ppo_actor",
        *remaining_losses,
        "future_attr_pred",
    ]


def _resolve_policy_architecture(
    *, mode: PredictiveMode, policy_architecture: PolicyArchitecture | str | None
) -> PolicyArchitecture | None:
    if isinstance(policy_architecture, str):
        return PolicyArchitecture.from_spec(policy_architecture)
    if policy_architecture is not None:
        return policy_architecture
    if mode == "fap":
        return DefaultFutureAttrPredConfig()
    return None


def _resolve_mode_loss(
    *,
    mode: PredictiveMode,
    vic_rec_core: VICRecCoreLossConfig | None,
    world_model: WorldModelLossConfig | None,
    ada_world: AdaWorldLossConfig | None,
    muesli: MuesliConfig | None,
    fap: FutureAttributePredictionLossConfig | None,
    use_retrace: bool,
) -> tuple[str, object, Any]:
    if mode == "vic_rec_core":
        return (
            "vic_rec_core",
            vic_rec_core or VICRecCoreLossConfig(),
            _splice_between_critic_and_actor,
        )
    if mode == "world_model":
        return (
            "world_model",
            world_model or WorldModelLossConfig(),
            _splice_requires_both_ppo_losses,
        )
    if mode == "ada_world":
        return (
            "ada_world",
            ada_world or AdaWorldLossConfig(),
            _splice_between_critic_and_actor,
        )
    if mode == "muesli":
        return (
            "muesli",
            muesli
            or MuesliConfig(
                use_retrace=use_retrace,
                prior_forward_minibatch_size=_COGSGUARD_MUESLI_PRIOR_FORWARD_MINIBATCH_SIZE,
            ),
            _splice_requires_both_ppo_losses,
        )
    if mode == "fap":
        return (
            "future_attr_pred",
            fap or FutureAttributePredictionLossConfig(),
            _splice_future_attr_pred,
        )
    raise ValueError(f"Unknown predictive mode: {mode}")


def _insert_mode_loss(
    tt: tools.TrainTool,
    *,
    mode: PredictiveMode,
    vic_rec_core: VICRecCoreLossConfig | None,
    world_model: WorldModelLossConfig | None,
    ada_world: AdaWorldLossConfig | None,
    muesli: MuesliConfig | None,
    fap: FutureAttributePredictionLossConfig | None,
    use_retrace: bool,
) -> None:
    loss_name, loss_cfg, splice_losses = _resolve_mode_loss(
        mode=mode,
        vic_rec_core=vic_rec_core,
        world_model=world_model,
        ada_world=ada_world,
        muesli=muesli,
        fap=fap,
        use_retrace=use_retrace,
    )

    losses = tt.trainer.losses
    updated_loss_cfgs = dict(losses.losses)
    updated_loss_cfgs[loss_name] = loss_cfg
    if loss_name != "future_attr_pred":
        ordered_loss_names = splice_losses(list(updated_loss_cfgs), loss_name)
    else:
        ordered_loss_names = splice_losses(list(updated_loss_cfgs))
    losses.losses = {name: updated_loss_cfgs[name] for name in ordered_loss_names}

    for slice_cfg in tt.trajectory_isolation.slices:
        slice_cfg.losses = (
            splice_losses(slice_cfg.losses, loss_name)
            if loss_name != "future_attr_pred"
            else splice_losses(slice_cfg.losses)
        )


def miner(
    mode: PredictiveMode = "vic_rec_core",
    num_agents: int = 4,
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
    max_steps: int = 1000,
    variants: str | Sequence[str] | None = ("no_objective", "miner"),
    teacher: Optional[TeacherConfig] = None,
    policy_architecture: PolicyArchitecture | str | None = None,
    vic_rec_core: VICRecCoreLossConfig | None = None,
    world_model: WorldModelLossConfig | None = None,
    ada_world: AdaWorldLossConfig | None = None,
    use_retrace: bool = True,
    muesli: MuesliConfig | None = None,
    fap: FutureAttributePredictionLossConfig | None = None,
) -> tools.TrainTool:
    tt = base_cogsguard.miner(
        num_agents=num_agents,
        layout=layout,
        max_steps=max_steps,
        variants=variants,
        teacher=teacher,
        policy_architecture=_resolve_policy_architecture(mode=mode, policy_architecture=policy_architecture),
    )
    _insert_mode_loss(
        tt,
        mode=mode,
        vic_rec_core=vic_rec_core,
        world_model=world_model,
        ada_world=ada_world,
        muesli=muesli,
        fap=fap,
        use_retrace=use_retrace,
    )
    tt.checkpointer.epoch_interval = 0
    tt.evaluator.epoch_interval = 0
    return tt


def train(
    mode: PredictiveMode = "vic_rec_core",
    variants: str | Sequence[str] | None = ("objective_mine",),
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
    num_agents: int = base_cogsguard.DEFAULT_NUM_AGENTS,
    max_steps: int = 1_000,
    policy_architecture: PolicyArchitecture | str | None = None,
    vic_rec_core: VICRecCoreLossConfig | None = None,
    world_model: WorldModelLossConfig | None = None,
    ada_world: AdaWorldLossConfig | None = None,
    use_retrace: bool = True,
    muesli: MuesliConfig | None = None,
    fap: FutureAttributePredictionLossConfig | None = None,
    **kwargs: Any,
) -> tools.TrainTool:
    tt = base_cogsguard.train(
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        policy_architecture=_resolve_policy_architecture(mode=mode, policy_architecture=policy_architecture),
        **kwargs,
    )
    _insert_mode_loss(
        tt,
        mode=mode,
        vic_rec_core=vic_rec_core,
        world_model=world_model,
        ada_world=ada_world,
        muesli=muesli,
        fap=fap,
        use_retrace=use_retrace,
    )
    return tt


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
) -> tools.EvaluateTool:
    return base_cogsguard.evaluate(policy_uris=policy_uris, variants=variants, layout=layout)


def play(
    policy_uri: str | None = None,
    variants: str | Sequence[str] | None = None,
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
) -> tools.PlayTool:
    return base_cogsguard.play(policy_uri=policy_uri, variants=variants, layout=layout)


def replay(
    policy_uri: str | None = None,
    variants: str | Sequence[str] | None = None,
    layout: base_cogsguard._CogsGuardLayout = base_cogsguard.DEFAULT_LAYOUT,
) -> tools.ReplayTool:
    return base_cogsguard.replay(policy_uri=policy_uri, variants=variants, layout=layout)

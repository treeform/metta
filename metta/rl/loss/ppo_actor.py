from typing import Any

import torch
from glp.ppo_actor import PPOActorLoss as PortablePPOActorLoss
from glp.ppo_actor import PPOActorLossConfig as PortablePPOActorLossConfig
from pydantic import Field

from metta.rl.loss.loss import LossConfig
from metta.rl.loss.portable_config_resolver import resolve_portable_cfg
from metta.rl.loss.portable_wrapper import PortableLossWrapper
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import TrainingEnvironment


class PPOActorConfig(LossConfig):
    # Clip coefficient (0.1-0.3 typical; Schulman et al. 2017)
    clip_coef: float = Field(default=0.22017136216163635, gt=0, le=1.0)
    # Entropy term weight from sweep
    ent_coef: float = Field(default=0.01, ge=0)
    # Relative weight for this actor loss
    loss_coef: float = Field(default=1.0, ge=0)

    # Actor-head routing keys so one PPOActor implementation can serve multiple heads.
    actor_name: str = "primary"
    log_prob_key: str = "act_log_prob"
    entropy_key: str = "entropy"
    importance_sampling_ratio_key: str | None = "importance_sampling_ratio"
    replay_ratio_key: str = "ratio"
    extra_action_keys: list[str] = Field(default_factory=list)
    advantages_key: str = "advantages"
    advantages_pg_key: str = "advantages_pg"
    priority_weights_key: str = "prio_weights"

    # Normalization and clipping
    # Advantage normalization toggle
    norm_adv: bool = True
    # Target KL for early stopping (None disables)
    target_kl: float | None = None

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> PortableLossWrapper:
        portable_cfg = PortablePPOActorLossConfig(
            clip_coef=self.clip_coef,
            ent_coef=self.ent_coef,
            loss_coef=self.loss_coef,
            actor_name=self.actor_name,
            log_prob_key=self.log_prob_key,
            entropy_key=self.entropy_key,
            importance_sampling_ratio_key=self.importance_sampling_ratio_key,
            replay_ratio_key=self.replay_ratio_key,
            extra_action_keys=list(self.extra_action_keys),
            advantages_key=self.advantages_key,
            advantages_pg_key=self.advantages_pg_key,
            priority_weights_key=self.priority_weights_key,
            norm_adv=self.norm_adv,
            target_kl=self.target_kl,
        )
        return PortableLossWrapper(
            policy_assets,
            trainer_cfg,
            env,
            device,
            instance_name,
            self,
            portable_loss=PortablePPOActorLoss(device=device, cfg=portable_cfg),
            portable_base_cfg=portable_cfg,
            portable_cfg_resolver=resolve_portable_cfg,
        )

from __future__ import annotations

import torch
import torch.nn as nn
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor

from glp.core.loss import Loss, LossConfig, LossStepResult, LossTrainInput, ReplayFieldSpec
from glp.core.protocols import TrainingContext
from glp.ppo.advantage import normalize_advantage_distributed

__all__ = ["PPOActorLoss", "PPOActorLossConfig"]


class PPOActorLossConfig(LossConfig):
    clip_coef: float = Field(gt=0, le=1.0)
    ent_coef: float = Field(ge=0)
    loss_coef: float = Field(ge=0)
    actor_name: str
    log_prob_key: str
    entropy_key: str
    importance_sampling_ratio_key: str | None
    replay_ratio_key: str
    extra_action_keys: list[str]
    advantages_key: str
    advantages_pg_key: str
    priority_weights_key: str
    target_kl: float | None
    norm_adv: bool = True


class PPOActorLoss(Loss):
    """Portable PPO actor loss."""

    __slots__ = ("_epoch_kl_sum", "_epoch_kl_count")

    cfg: PPOActorLossConfig

    def __init__(
        self,
        *,
        device: torch.device,
        cfg: PPOActorLossConfig,
        policy: nn.Module | None = None,
    ) -> None:
        super().__init__(device=device, cfg=cfg, policy=policy)
        self._epoch_kl_sum = 0.0
        self._epoch_kl_count = 0

    def on_epoch_start(self, context: TrainingContext | None = None) -> None:
        _ = context
        self._epoch_kl_sum = 0.0
        self._epoch_kl_count = 0

    def replay_field_specs(self) -> tuple[ReplayFieldSpec, ...]:
        fields: list[ReplayFieldSpec] = [
            ReplayFieldSpec(
                key=self.cfg.log_prob_key,
                kind="continuous",
                dtype=torch.float32,
            )
        ]
        seen = {self.cfg.log_prob_key}
        for key in self.cfg.extra_action_keys:
            if key in seen:
                continue
            seen.add(key)
            fields.append(
                ReplayFieldSpec(
                    key=key,
                    kind="discrete",
                    dtype=torch.int32,
                )
            )
        return tuple(fields)

    def required_policy_output_keys(self) -> set[str]:
        return {self.cfg.log_prob_key, self.cfg.entropy_key}

    def run_train(self, step: LossTrainInput, context: TrainingContext) -> LossStepResult:
        _ = context
        minibatch = step.minibatch_td
        if minibatch.batch_size.numel() == 0:
            return LossStepResult(loss=self._zero(), shared_td=step.shared_td)

        stop_update_epoch = False
        if step.scalars.mb_idx > 0 and self.cfg.target_kl is not None and self._epoch_kl_count > 0:
            avg_kl = self._epoch_kl_sum / self._epoch_kl_count
            stop_update_epoch = avg_kl > float(self.cfg.target_kl)

        if self.cfg.log_prob_key not in minibatch:
            raise RuntimeError(
                f"PPOActor[{self.cfg.actor_name}] expected minibatch['{self.cfg.log_prob_key}'], but it was missing."
            )
        if self.cfg.log_prob_key not in step.train_td:
            raise RuntimeError(
                f"PPOActor[{self.cfg.actor_name}] expected policy_td['{self.cfg.log_prob_key}'], but it was missing."
            )
        if self.cfg.entropy_key not in step.train_td:
            raise RuntimeError(
                f"PPOActor[{self.cfg.actor_name}] expected policy_td['{self.cfg.entropy_key}'], but it was missing."
            )

        old_logprob: Tensor = minibatch[self.cfg.log_prob_key]
        new_logprob = step.train_td[self.cfg.log_prob_key].reshape(old_logprob.shape)
        entropy: Tensor = step.train_td[self.cfg.entropy_key]

        importance_sampling_ratio = None
        if (
            self.cfg.importance_sampling_ratio_key is not None
            and self.cfg.importance_sampling_ratio_key in step.shared_td.keys()
        ):
            importance_sampling_ratio = step.shared_td[self.cfg.importance_sampling_ratio_key]

        if self.cfg.advantages_pg_key in step.shared_td.keys():
            advantages = step.shared_td[self.cfg.advantages_pg_key]
        elif self.cfg.advantages_key in step.shared_td.keys():
            advantages = step.shared_td[self.cfg.advantages_key]
        else:
            raise RuntimeError(
                "PPOActor expected advantages in shared_loss_data, but none were found. "
                "Ensure PPOCritic runs before PPOActor."
            )

        advantages = normalize_advantage_distributed(advantages.detach(), self.cfg.norm_adv)
        advantages = step.shared_td[self.cfg.priority_weights_key] * advantages

        pg_loss, importance_sampling_ratio, approx_kl, clipfrac = self._ppo_policy_loss(
            advantages=advantages,
            old_logprob=old_logprob,
            new_logprob=new_logprob,
            ratio=importance_sampling_ratio,
        )
        entropy_loss = entropy.mean()
        total_loss = float(self.cfg.loss_coef) * pg_loss - float(self.cfg.ent_coef) * entropy_loss

        if self.replay is None:
            raise RuntimeError("PPOActorLoss requires an attached replay buffer")
        if step.indices is None:
            raise RuntimeError("PPOActorLoss requires LossTrainInput.indices to update replay ratios")

        update_td = TensorDict(
            {self.cfg.replay_ratio_key: importance_sampling_ratio.detach()},
            batch_size=minibatch.batch_size,
        )
        self.replay.update(step.indices[:, 0], update_td)

        approx_kl_value = float(approx_kl.item())
        self._epoch_kl_sum += approx_kl_value
        self._epoch_kl_count += 1

        return LossStepResult(
            loss=total_loss,
            shared_td=step.shared_td,
            metrics={
                "policy_loss": float(pg_loss.item()),
                "entropy": float(entropy_loss.item()),
                "approx_kl": approx_kl_value,
                "clipfrac": float(clipfrac.item()),
                "importance": float(importance_sampling_ratio.mean().item()),
                "current_logprobs": float(new_logprob.mean().item()),
            },
            stop_update_epoch=stop_update_epoch,
        )

    def _ppo_policy_loss(
        self,
        *,
        advantages: Tensor,
        old_logprob: Tensor,
        new_logprob: Tensor,
        ratio: Tensor | None = None,
    ) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        if ratio is None:
            logratio = torch.clamp(new_logprob - old_logprob, -10, 10)
            ratio = logratio.exp()

        pg_loss1 = -advantages * ratio
        pg_loss2 = -advantages * torch.clamp(
            ratio,
            1 - float(self.cfg.clip_coef),
            1 + float(self.cfg.clip_coef),
        )
        pg_loss = torch.max(pg_loss1, pg_loss2).mean()

        logratio_metric = new_logprob - old_logprob
        approx_kl = ((ratio - 1) - logratio_metric).mean()
        clipfrac = ((ratio - 1.0).abs() > float(self.cfg.clip_coef)).float().mean()
        return pg_loss, ratio, approx_kl, clipfrac

    def _zero(self) -> Tensor:
        return torch.tensor(0.0, device=self.device, dtype=torch.float32)

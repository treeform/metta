"""Muesli-style auxiliary loss with CMPO regularization and latent-model training."""

from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from typing import Any, Mapping, Optional, cast

import torch
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor
from torch.nn.parallel import DistributedDataParallel
from torchrl.data import Composite

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.loss.world_model import WorldModelConfig, WorldModelLoss, WorldModelLossConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment
from metta.rl.utils import forward_policy_for_training

MuesliWorldModelConfig = WorldModelConfig


class MuesliConfig(LossConfig):
    temperature: float = Field(default=2.0, gt=0)
    adv_clip: float = Field(default=0.25, gt=0)
    norm_adv: bool = True
    kl_coef: float = Field(default=0.3, ge=0)
    use_ema_prior: bool = True
    prior_ema_decay: float = Field(default=0.95, ge=0, le=1.0)
    prior_forward_minibatch_size: int | None = Field(default=4096, gt=0)
    warmup_epochs: int = Field(default=0, ge=0)
    use_retrace: bool = True
    retrace_lambda: float | None = Field(default=None, ge=0, le=1.0)
    retrace_gamma: float | None = Field(default=None, ge=0, le=1.0)
    retrace_rho_clip: float = Field(default=1.0, gt=0)
    retrace_c_clip: float = Field(default=1.0, gt=0)
    world_model: WorldModelConfig = Field(default_factory=WorldModelConfig)

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "Muesli":
        return Muesli(policy_assets, trainer_cfg, env, device, instance_name, self)


class Muesli(Loss):
    cfg: MuesliConfig

    __slots__ = ("_wm_loss", "_ema_state", "_cached_policy")

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: MuesliConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        wm_loss_cfg = WorldModelLossConfig(world_model=cfg.world_model)
        self._wm_loss = WorldModelLoss(policy_assets, trainer_cfg, env, device, f"{instance_name}__wm", wm_loss_cfg)
        self._ema_state: dict[str, Tensor] | None = None
        self._cached_policy: Any = None

    @property
    def action_dim(self) -> int:
        return self._wm_loss.action_dim

    @property
    def latent_dim(self) -> int:
        return self._wm_loss.latent_dim

    @property
    def world_model(self):
        return self._wm_loss.world_model

    @property
    def world_model_opt(self):
        return self._wm_loss.world_model_opt

    def get_experience_spec(self) -> Composite:
        return Composite()

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        return {"core", "values", "full_log_probs", "act_log_prob"}

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        assert self.loss_tracker is not None

        minibatch = cast(TensorDict, shared_loss_data["sampled_mb"])
        if minibatch.batch_size.numel() == 0:
            return self._zero(), shared_loss_data, False

        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        core = policy_td["core"].to(dtype=torch.float32)
        if core.dim() != 3:
            raise RuntimeError(f"Muesli expected policy_td['core'] to be rank-3 [B, T, H], got {tuple(core.shape)}")

        self._wm_loss.ensure_world_model(latent_dim=int(core.shape[-1]))
        if self.cfg.use_ema_prior:
            self._ensure_ema_state(context)

        prior_log_probs = self._get_prior_log_probs(minibatch, policy_td, context)
        target_policy = self._build_cmpo_targets(
            latent=core,
            prior_log_probs=prior_log_probs,
            gamma=self._gamma(context),
        )
        retrace_advantages: Tensor | None = None
        if self.cfg.use_retrace:
            retrace_advantages = self._compute_retrace_advantages(
                minibatch=minibatch,
                policy_td=policy_td,
                context=context,
            )
            value_targets = self._retrace_value_targets(policy_td=policy_td, retrace_advantages=retrace_advantages)
        else:
            value_targets = self._world_model_value_targets(minibatch)

        world_model_loss = self._wm_loss.train_world_model(
            latent=core.detach(),
            actions=self._wm_loss._action_indices(minibatch["actions"]),
            rewards=self._wm_loss._scalar_time_series(minibatch["rewards"]),
            dones=self._wm_loss._done_mask(minibatch),
            value_targets=value_targets.detach(),
            policy_targets=target_policy.detach(),
        )
        trunk_world_model_loss = self._wm_loss.compute_trunk_world_model_loss(
            latent=core,
            actions=self._wm_loss._action_indices(minibatch["actions"]),
            rewards=self._wm_loss._scalar_time_series(minibatch["rewards"]),
            dones=self._wm_loss._done_mask(minibatch),
            value_targets=value_targets.detach(),
            policy_targets=target_policy.detach(),
        )
        for k, v in self._wm_loss.loss_tracker.items():
            self.loss_tracker[k].extend(v)
        self._wm_loss.loss_tracker.clear()
        self.loss_tracker["world_model_total_loss"].append(float(world_model_loss.item()))
        self.loss_tracker["world_model_trunk_loss"].append(float(trunk_world_model_loss.item()))

        policy_loss = self._zero()
        if self._warmup_complete(context):
            if self.cfg.use_retrace:
                assert retrace_advantages is not None
                shared_loss_data["advantages_pg"] = retrace_advantages.detach()

            online_log_probs = policy_td["full_log_probs"].reshape(target_policy.shape)
            target_log_probs = target_policy.clamp_min(1e-8).log()
            kl = (target_policy.detach() * (target_log_probs.detach() - online_log_probs)).sum(dim=-1).mean()
            policy_loss = self.cfg.kl_coef * kl

            self.loss_tracker["cmpo_kl"].append(float(kl.item()))
            self.loss_tracker["cmpo_target_entropy"].append(
                float((-(target_policy.detach() * target_log_probs.detach()).sum(dim=-1).mean()).item())
            )
        else:
            self.loss_tracker["cmpo_kl"].append(0.0)
            self.loss_tracker["cmpo_target_entropy"].append(0.0)

        self.loss_tracker["policy_loss"].append(float(policy_loss.item()))
        total_loss = trunk_world_model_loss + policy_loss
        return total_loss, shared_loss_data, False

    def on_mb_end(self, context: ComponentContext | None, mb_idx: int) -> None:
        super().on_mb_end(context, mb_idx)
        if self.cfg.use_ema_prior:
            self._update_ema()

    # --- EMA prior policy ---

    @staticmethod
    def _unwrap(policy: Any) -> Any:
        """Strip DDP wrapper if present to get the raw nn.Module."""
        return policy.module if isinstance(policy, DistributedDataParallel) else policy

    def _ensure_ema_state(self, context: ComponentContext | None = None) -> None:
        self._ensure_context(context)
        if self._ema_state is not None:
            return
        self._cached_policy = self._unwrap(self.policy)
        self._ema_state = {k: v.detach().clone() for k, v in self._cached_policy.state_dict().items()}

    def _update_ema(self) -> None:
        if self._ema_state is None or self._cached_policy is None:
            return
        decay = float(self.cfg.prior_ema_decay)
        with torch.no_grad():
            for k, online_val in self._cached_policy.state_dict().items():
                ema_val = self._ema_state[k]
                if ema_val.is_floating_point():
                    ema_val.mul_(decay).add_(online_val, alpha=1.0 - decay)
                else:
                    ema_val.copy_(online_val)

    @contextmanager
    def _swap_ema_params(self):
        """Temporarily swap policy params with EMA state for a forward pass."""
        assert self._ema_state is not None
        assert self._cached_policy is not None
        policy = self._cached_policy
        saved: dict[str, Tensor] = {}
        for name, param in policy.named_parameters():
            saved[name] = param.data
            param.data = self._ema_state[name]
        for name, buf in policy.named_buffers():
            saved[name] = buf.data
            if name in self._ema_state:
                buf.data = self._ema_state[name]
        try:
            yield
        finally:
            for name, param in policy.named_parameters():
                param.data = saved[name]
            for name, buf in policy.named_buffers():
                if name in saved:
                    buf.data = saved[name]

    def _get_prior_log_probs(
        self,
        minibatch: TensorDict,
        policy_td: TensorDict,
        context: ComponentContext,
    ) -> Tensor:
        batch_size, time_steps = minibatch.batch_size
        if self._ema_state is None:
            return policy_td["full_log_probs"].reshape(batch_size, time_steps, -1).detach()

        chunk_steps = self.cfg.prior_forward_minibatch_size
        sequences_per_chunk = batch_size
        if chunk_steps is not None:
            sequences_per_chunk = max(1, min(batch_size, int(chunk_steps) // time_steps))
        policy_spec = self._cached_policy.get_agent_experience_spec()
        with self._swap_ema_params(), torch.no_grad():
            if sequences_per_chunk >= batch_size:
                prior_td = forward_policy_for_training(self._cached_policy, minibatch, policy_spec)
                return prior_td["full_log_probs"].reshape(batch_size, time_steps, -1).detach()

            prior_log_prob_chunks: list[Tensor] = []
            for start in range(0, batch_size, sequences_per_chunk):
                minibatch_chunk = minibatch[start : start + sequences_per_chunk]
                prior_td_chunk = forward_policy_for_training(self._cached_policy, minibatch_chunk, policy_spec)
                prior_log_prob_chunks.append(
                    prior_td_chunk["full_log_probs"].reshape(minibatch_chunk.batch_size[0], time_steps, -1)
                )
        return torch.cat(prior_log_prob_chunks, dim=0).detach()

    # --- CMPO target construction ---

    def _build_cmpo_targets(self, *, latent: Tensor, prior_log_probs: Tensor, gamma: float) -> Tensor:
        batch_size, time_steps, _ = latent.shape
        q_values = self._wm_loss.compute_q_values(latent.reshape(batch_size * time_steps, self.latent_dim), gamma=gamma)
        q_values = q_values.reshape(batch_size, time_steps, self.action_dim)

        prior_probs = prior_log_probs.exp()
        prior_values = (prior_probs * q_values).sum(dim=-1, keepdim=True)
        advantages = q_values - prior_values
        if self.cfg.norm_adv:
            advantages = advantages / advantages.std(dim=-1, keepdim=True).clamp(min=1e-6)

        scaled_advantages = (advantages / self.cfg.temperature).clamp(-self.cfg.adv_clip, self.cfg.adv_clip)
        target_policy = prior_probs * torch.exp(scaled_advantages)
        target_policy = target_policy / target_policy.sum(dim=-1, keepdim=True).clamp(min=1e-8)
        return target_policy

    def _world_model_value_targets(self, minibatch: TensorDict) -> Tensor:
        if "returns" not in minibatch:
            raise RuntimeError(
                "Muesli requires sampled_mb['returns'] for world-model value targets. "
                "Ensure PPOCritic runs before Muesli and materializes return targets."
            )
        return self._scalar_time_series(minibatch["returns"])

    def _retrace_value_targets(self, *, policy_td: TensorDict, retrace_advantages: Tensor) -> Tensor:
        values = self._scalar_time_series(policy_td["values"]).reshape(retrace_advantages.shape)
        return (values + retrace_advantages).detach()

    # --- Retrace ---

    def _compute_retrace_advantages(
        self,
        *,
        minibatch: TensorDict,
        policy_td: TensorDict,
        context: ComponentContext,
    ) -> Tensor:
        with torch.no_grad():
            old_log_prob = self._scalar_time_series(minibatch["act_log_prob"])
            new_log_prob = self._scalar_time_series(policy_td["act_log_prob"]).reshape(old_log_prob.shape)
            values = self._scalar_time_series(policy_td["values"]).reshape(old_log_prob.shape)
            rewards = self._scalar_time_series(minibatch["rewards"])
            reward_baseline = self._scalar_time_series(minibatch["reward_baseline"])
            dones = self._wm_loss._done_mask(minibatch)

            gamma = self.cfg.retrace_gamma if self.cfg.retrace_gamma is not None else self._gamma(context)
            retrace_lambda = self.cfg.retrace_lambda
            if retrace_lambda is None:
                slice_cfg = getattr(context, "current_slice_cfg", None)
                if slice_cfg is None:
                    retrace_lambda = float(self.trainer_cfg.advantage.gae_lambda)
                else:
                    retrace_lambda = float(slice_cfg.advantage.gae_lambda)

            rho = (new_log_prob - old_log_prob).clamp(-10.0, 10.0).exp()
            rho_bar = rho.clamp(max=self.cfg.retrace_rho_clip)
            c = rho.clamp(max=self.cfg.retrace_c_clip) * float(retrace_lambda)

            advantages = torch.zeros_like(values)
            centered_rewards = rewards - reward_baseline
            if values.shape[1] <= 1:
                return advantages

            for t in range(values.shape[1] - 2, -1, -1):
                nonterminal = (~dones[:, t + 1]).to(dtype=values.dtype)
                delta = centered_rewards[:, t + 1] + gamma * nonterminal * values[:, t + 1] - values[:, t]
                advantages[:, t] = rho_bar[:, t] * delta + gamma * nonterminal * c[:, t] * advantages[:, t + 1]

            self.loss_tracker["retrace_advantage_abs"].append(float(advantages.abs().mean().item()))
            self.loss_tracker["retrace_rho_mean"].append(float(rho.mean().item()))
            return advantages

    # --- Helpers ---

    def _warmup_complete(self, context: ComponentContext) -> bool:
        return int(context.epoch) >= int(self.cfg.warmup_epochs)

    def _gamma(self, context: ComponentContext) -> float:
        slice_cfg = getattr(context, "current_slice_cfg", None)
        if slice_cfg is not None:
            return float(slice_cfg.advantage.gamma)
        return float(self.trainer_cfg.advantage.gamma)

    def _scalar_time_series(self, value: Tensor) -> Tensor:
        if value.dim() == 3 and value.shape[-1] == 1:
            return value.squeeze(-1).to(dtype=torch.float32)
        return value.to(dtype=torch.float32)

    # --- State dict (delegates world model state to _wm_loss) ---

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        wm_state = self._wm_loss.state_dict()
        state.update(wm_state)
        if self._ema_state is not None:
            state["prior_model"] = {k: v.cpu() for k, v in self._ema_state.items()}
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        missing, unexpected = super().load_state_dict(
            {k: v for k, v in state_dict.items() if k in self._state_attrs},
            strict=False,
        )

        wm_missing, wm_unexpected = self._wm_loss.load_state_dict(state_dict, strict=strict)
        missing.extend(wm_missing)
        unexpected.extend(wm_unexpected)

        if "prior_model" in state_dict:
            self._ema_state = {
                k: v.to(self.device) if isinstance(v, Tensor) else v for k, v in state_dict["prior_model"].items()
            }
        elif strict:
            missing.append("prior_model")

        return missing, unexpected

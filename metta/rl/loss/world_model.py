"""Latent world-model loss: learns dynamics, reward, value, and policy predictions in latent space.

Usable standalone or as a building block inside composite losses (e.g. Muesli).
The model operates on the policy trunk's "core" representation and rolls forward
under one-hot actions to predict next-latent, reward, value, and policy targets.
"""

from __future__ import annotations

from collections import OrderedDict
from contextlib import contextmanager
from typing import Any, Mapping, Optional, cast

import torch
import torch.nn as nn
import torch.nn.functional as F
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor
from torchrl.data import Composite

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment
from mettagrid.base_config import Config


def _build_mlp(input_dim: int, hidden_dims: list[int], output_dim: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    last_dim = input_dim
    for hidden_dim in hidden_dims:
        layers.append(nn.Linear(last_dim, hidden_dim))
        layers.append(nn.LayerNorm(hidden_dim))
        layers.append(nn.SiLU())
        last_dim = hidden_dim
    layers.append(nn.Linear(last_dim, output_dim))
    return nn.Sequential(*layers)


class LatentDynamicsModel(nn.Module):
    def __init__(self, latent_dim: int, action_dim: int, hidden_dims: list[int]) -> None:
        super().__init__()
        self.latent_dim = latent_dim
        self.action_dim = action_dim
        self.dynamics = _build_mlp(latent_dim + action_dim, hidden_dims, latent_dim)
        self.latent_norm = nn.LayerNorm(latent_dim)
        self.reward_head = _build_mlp(latent_dim, hidden_dims, 1)
        self.value_head = _build_mlp(latent_dim, hidden_dims, 1)
        self.policy_head = _build_mlp(latent_dim, hidden_dims, action_dim)

    def next_latent(self, latent: Tensor, action_one_hot: Tensor) -> Tensor:
        delta = self.dynamics(torch.cat((latent, action_one_hot), dim=-1))
        return self.latent_norm(latent + delta)

    def predict(self, latent: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        reward = self.reward_head(latent).squeeze(-1)
        value = self.value_head(latent).squeeze(-1)
        policy_logits = self.policy_head(latent)
        return reward, value, policy_logits


class WorldModelConfig(Config):
    hidden_dims: list[int] = Field(default_factory=lambda: [512, 512])
    learning_rate: float = Field(default=0.00737503357231617, gt=0)  # used to be 3e-4
    gradient_clip: float = Field(default=1.0, gt=0)
    unroll_steps: int = Field(default=5, ge=1)
    q_value_batch_size: int | None = Field(default=None, gt=0)
    latent_coef: float = Field(default=1.0, ge=0)
    reward_coef: float = Field(default=1.0, ge=0)
    value_coef: float = Field(default=1.0, ge=0)
    policy_coef: float = Field(default=1.0, ge=0)


class WorldModelLossConfig(LossConfig):
    world_model: WorldModelConfig = Field(default_factory=WorldModelConfig)

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "WorldModelLoss":
        return WorldModelLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class WorldModelLoss(Loss):
    """Standalone latent world-model loss.

    Reads the policy trunk ("core") from the shared forward pass, detaches it,
    and trains a separate LatentDynamicsModel to predict next-latent states,
    rewards, values, and policy targets over multi-step rollouts.

    When used standalone, value targets come from rollout returns and policy
    targets come from the online policy's action distribution. When used as a
    component of a composite loss (e.g. Muesli), callers can supply external
    targets via ``train_world_model``.
    """

    cfg: WorldModelLossConfig

    __slots__ = ("action_dim", "latent_dim", "world_model", "world_model_opt")

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: WorldModelLossConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.action_dim = int(env.single_action_space.n)
        self.latent_dim = 0
        self.world_model: LatentDynamicsModel | None = None
        self.world_model_opt: torch.optim.Optimizer | None = None

    def get_experience_spec(self) -> Composite:
        return Composite()

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        return {"core", "full_log_probs"}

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
            raise RuntimeError(
                f"WorldModelLoss expected policy_td['core'] to be rank-3 [B, T, H], got {tuple(core.shape)}"
            )

        self._ensure_world_model(latent_dim=int(core.shape[-1]))

        value_targets = self._world_model_value_targets(minibatch)
        full_log_probs = policy_td["full_log_probs"].to(dtype=torch.float32)
        batch_size, time_steps = core.shape[0], core.shape[1]
        policy_probs = full_log_probs.reshape(batch_size, time_steps, -1).exp()

        world_model_loss = self.train_world_model(
            latent=core.detach(),
            actions=self._action_indices(minibatch["actions"]),
            rewards=self._scalar_time_series(minibatch["rewards"]),
            dones=self._done_mask(minibatch),
            value_targets=value_targets.detach(),
            policy_targets=policy_probs.detach(),
        )
        self.loss_tracker["world_model_total_loss"].append(float(world_model_loss.item()))

        return self._zero(), shared_loss_data, False

    # --- Core world model operations (usable by composite losses) ---

    def ensure_world_model(self, *, latent_dim: int) -> None:
        self._ensure_world_model(latent_dim=latent_dim)

    def compute_q_values(self, latent: Tensor, *, gamma: float) -> Tensor:
        """One-step Q-value estimates for all actions from each latent state."""
        assert self.world_model is not None

        num_states = int(latent.shape[0])
        q_values = torch.zeros((num_states, self.action_dim), device=latent.device, dtype=latent.dtype)
        action_eye = torch.eye(self.action_dim, device=latent.device, dtype=latent.dtype)

        wm_cfg = self.cfg.world_model
        max_pairs = wm_cfg.q_value_batch_size or int(getattr(self.trainer_cfg, "minibatch_size", 256))
        states_per_chunk = max(1, int(max_pairs) // self.action_dim)

        latent = self.world_model.latent_norm(latent)

        with torch.no_grad():
            for start in range(0, num_states, states_per_chunk):
                end = min(start + states_per_chunk, num_states)
                latent_chunk = latent[start:end]
                expanded_latent = latent_chunk.unsqueeze(1).expand(end - start, self.action_dim, self.latent_dim)
                expanded_actions = action_eye.unsqueeze(0).expand(end - start, self.action_dim, self.action_dim)

                flat_latent = expanded_latent.reshape((end - start) * self.action_dim, self.latent_dim)
                flat_actions = expanded_actions.reshape((end - start) * self.action_dim, self.action_dim)
                next_latent = self.world_model.next_latent(flat_latent, flat_actions)
                reward, value, _ = self.world_model.predict(next_latent)
                q_values[start:end] = (reward + gamma * value).reshape(end - start, self.action_dim)

        return q_values

    def train_world_model(
        self,
        *,
        latent: Tensor,
        actions: Tensor,
        rewards: Tensor,
        dones: Tensor,
        value_targets: Tensor,
        policy_targets: Tensor,
        retain_graph: bool = False,
    ) -> Tensor:
        """Multi-step unroll training of the latent dynamics model.

        This is the core training routine. ``run_train`` calls it with
        rollout-return value targets plus online-policy action targets;
        composite losses like Muesli can call it directly with their own
        externally constructed targets.
        """
        assert self.world_model is not None
        assert self.world_model_opt is not None

        total_loss = self.compute_world_model_loss(
            latent=latent,
            actions=actions,
            rewards=rewards,
            dones=dones,
            value_targets=value_targets,
            policy_targets=policy_targets,
            record_metrics=True,
        )
        if total_loss.grad_fn is None and not total_loss.requires_grad:
            return total_loss

        self.world_model_opt.zero_grad()
        total_loss.backward(retain_graph=retain_graph)
        torch.nn.utils.clip_grad_norm_(self.world_model.parameters(), self.cfg.world_model.gradient_clip)
        self.world_model_opt.step()
        return total_loss.detach()

    def compute_world_model_loss(
        self,
        *,
        latent: Tensor,
        actions: Tensor,
        rewards: Tensor,
        dones: Tensor,
        value_targets: Tensor,
        policy_targets: Tensor,
        record_metrics: bool = True,
    ) -> Tensor:
        """Compute multi-step world-model loss without running optimizer steps."""
        assert self.world_model is not None

        wm_cfg = self.cfg.world_model
        batch_size, time_steps, _ = latent.shape
        max_unroll = min(int(wm_cfg.unroll_steps), time_steps - 1)
        if max_unroll <= 0:
            return self._zero()

        action_one_hot = F.one_hot(actions.long(), num_classes=self.action_dim).to(dtype=latent.dtype)
        latent_norm = self.world_model.latent_norm
        latent = latent_norm(latent)
        predicted = latent[:, :-1, :]
        valid = torch.ones((batch_size, time_steps - 1), device=latent.device, dtype=latent.dtype)
        terminals = dones.to(dtype=torch.bool)

        total_loss = torch.tensor(0.0, device=self.device, dtype=latent.dtype)
        any_valid = False

        for step in range(1, max_unroll + 1):
            action_slice = action_one_hot[:, step - 1 : step - 1 + predicted.shape[1], :]
            predicted = self.world_model.next_latent(
                predicted.reshape(-1, self.latent_dim),
                action_slice.reshape(-1, self.action_dim),
            ).reshape(batch_size, -1, self.latent_dim)

            target_latent = latent[:, step:, :]
            target_rewards = rewards[:, step:]
            target_values = value_targets[:, step:]
            target_policy = policy_targets[:, step:, :]

            latent_loss = self._masked_mse(predicted, target_latent, valid)
            reward_pred, value_pred, policy_logits = self.world_model.predict(predicted.reshape(-1, self.latent_dim))
            reward_pred = reward_pred.reshape(batch_size, -1)
            value_pred = value_pred.reshape(batch_size, -1)
            policy_logits = policy_logits.reshape(batch_size, -1, self.action_dim)

            reward_loss = self._masked_mse(reward_pred, target_rewards, valid)
            value_loss = self._masked_mse(value_pred, target_values, valid)
            policy_loss = self._masked_policy_loss(policy_logits, target_policy, valid)

            step_total = (
                wm_cfg.latent_coef * latent_loss
                + wm_cfg.reward_coef * reward_loss
                + wm_cfg.value_coef * value_loss
                + wm_cfg.policy_coef * policy_loss
            )
            total_loss = total_loss + step_total
            any_valid = any_valid or bool(valid.any())

            if record_metrics:
                self.loss_tracker[f"world_model_latent_loss_step_{step}"].append(float(latent_loss.item()))
                self.loss_tracker[f"world_model_reward_loss_step_{step}"].append(float(reward_loss.item()))
                self.loss_tracker[f"world_model_value_loss_step_{step}"].append(float(value_loss.item()))
                self.loss_tracker[f"world_model_policy_loss_step_{step}"].append(float(policy_loss.item()))

            if step == max_unroll:
                break

            valid = valid[:, :-1] * (~terminals[:, step:-1]).to(dtype=valid.dtype)
            predicted = predicted[:, :-1, :]
            if predicted.shape[1] == 0:
                break

        if not any_valid:
            return self._zero()
        return total_loss

    def compute_trunk_world_model_loss(
        self,
        *,
        latent: Tensor,
        actions: Tensor,
        rewards: Tensor,
        dones: Tensor,
        value_targets: Tensor,
        policy_targets: Tensor,
    ) -> Tensor:
        """Compute world-model objective for trunk updates while freezing model weights."""
        with self._freeze_world_model_params():
            return self.compute_world_model_loss(
                latent=latent,
                actions=actions,
                rewards=rewards,
                dones=dones,
                value_targets=value_targets,
                policy_targets=policy_targets,
                record_metrics=False,
            )

    # --- State dict ---

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        state["latent_dim"] = self.latent_dim
        state["action_dim"] = self.action_dim

        if self.world_model is not None:
            state["world_model"] = {k: v.cpu() for k, v in self.world_model.state_dict().items()}
        if self.world_model_opt is not None:
            opt_state = self.world_model_opt.state_dict()
            state["world_model_opt"] = {
                "state": {
                    key: {
                        sub_key: sub_val.cpu() if isinstance(sub_val, Tensor) else sub_val
                        for sub_key, sub_val in value.items()
                    }
                    for key, value in opt_state["state"].items()
                },
                "param_groups": opt_state["param_groups"],
            }
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        missing, unexpected = super().load_state_dict(
            {k: v for k, v in state_dict.items() if k in self._state_attrs},
            strict=False,
        )

        latent_dim = int(state_dict.get("latent_dim", 0))
        if latent_dim > 0 and self.world_model is None:
            self._ensure_world_model(latent_dim=latent_dim)

        if "world_model" in state_dict:
            assert self.world_model is not None
            self.world_model.load_state_dict(state_dict["world_model"])
        elif strict:
            missing.append("world_model")

        if "world_model_opt" in state_dict:
            assert self.world_model_opt is not None
            opt_state = state_dict["world_model_opt"]
            device_opt_state = {
                "state": {
                    key: {
                        sub_key: sub_val.to(self.device) if isinstance(sub_val, Tensor) else sub_val
                        for sub_key, sub_val in value.items()
                    }
                    for key, value in opt_state["state"].items()
                },
                "param_groups": opt_state["param_groups"],
            }
            self.world_model_opt.load_state_dict(device_opt_state)
        elif strict:
            missing.append("world_model_opt")

        return missing, unexpected

    # --- Internal helpers ---

    def _ensure_world_model(self, *, latent_dim: int) -> None:
        if self.world_model is not None:
            if latent_dim != self.latent_dim:
                raise RuntimeError(
                    f"WorldModelLoss latent dim changed from {self.latent_dim} to {latent_dim}; "
                    "checkpoint is incompatible."
                )
            return

        wm_cfg = self.cfg.world_model
        self.latent_dim = latent_dim
        self.world_model = LatentDynamicsModel(
            latent_dim=latent_dim,
            action_dim=self.action_dim,
            hidden_dims=wm_cfg.hidden_dims,
        ).to(self.device)
        self.world_model_opt = torch.optim.Adam(
            self.world_model.parameters(),
            lr=wm_cfg.learning_rate,
        )

    @contextmanager
    def _freeze_world_model_params(self):
        assert self.world_model is not None
        params = list(self.world_model.parameters())
        requires_grad = [param.requires_grad for param in params]
        for param in params:
            param.requires_grad_(False)
        try:
            yield
        finally:
            for param, prev_requires_grad in zip(params, requires_grad, strict=True):
                param.requires_grad_(prev_requires_grad)

    def _action_indices(self, actions: Tensor) -> Tensor:
        if actions.dim() == 3:
            return actions[..., 0]
        if actions.dim() == 2:
            return actions
        return actions.reshape(1, -1)

    def _scalar_time_series(self, value: Tensor) -> Tensor:
        if value.dim() == 3 and value.shape[-1] == 1:
            return value.squeeze(-1).to(dtype=torch.float32)
        return value.to(dtype=torch.float32)

    def _world_model_value_targets(self, minibatch: TensorDict) -> Tensor:
        if "returns" not in minibatch:
            raise RuntimeError(
                "WorldModelLoss requires sampled_mb['returns'] for world-model value targets. "
                "Ensure PPOCritic runs before WorldModelLoss and materializes return targets."
            )
        return self._scalar_time_series(minibatch["returns"])

    def _done_mask(self, minibatch: TensorDict) -> Tensor:
        dones = self._scalar_time_series(minibatch["dones"]) > 0.5
        truncateds = self._scalar_time_series(minibatch["truncateds"]) > 0.5
        return torch.logical_or(dones, truncateds)

    @staticmethod
    def _masked_mse(prediction: Tensor, target: Tensor, mask: Tensor) -> Tensor:
        expanded_mask = mask if prediction.dim() == mask.dim() else mask.unsqueeze(-1)
        squared_error = (prediction - target).pow(2) * expanded_mask
        denom = expanded_mask.sum().clamp(min=1.0)
        return squared_error.sum() / denom

    @staticmethod
    def _masked_policy_loss(logits: Tensor, target_policy: Tensor, mask: Tensor) -> Tensor:
        log_probs = F.log_softmax(logits, dim=-1)
        cross_entropy = -(target_policy * log_probs).sum(dim=-1)
        denom = mask.sum().clamp(min=1.0)
        return (cross_entropy * mask).sum() / denom

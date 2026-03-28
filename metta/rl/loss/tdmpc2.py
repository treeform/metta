from __future__ import annotations

from collections import OrderedDict
from typing import Any, Mapping, Optional, cast

import torch
import torch.nn as nn
import torch.nn.functional as F
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.training import ComponentContext, TrainingEnvironment


def _build_mlp(input_dim: int, hidden_dims: list[int], output_dim: int) -> nn.Linear | nn.Sequential:
    if not hidden_dims:
        return nn.Linear(input_dim, output_dim)

    layers: list[nn.Module] = []
    last_dim = input_dim
    for hidden_dim in hidden_dims:
        layers.append(nn.Linear(last_dim, hidden_dim))
        layers.append(nn.ReLU())
        last_dim = hidden_dim
    layers.append(nn.Linear(last_dim, output_dim))
    return nn.Sequential(*layers)


class TDMPC2WorldModel(nn.Module):
    def __init__(self, latent_dim: int, action_dim: int, hidden_dims: list[int]) -> None:
        super().__init__()
        input_dim = latent_dim + action_dim
        self.transition_net = _build_mlp(input_dim, hidden_dims, latent_dim)
        self.reward_net = _build_mlp(input_dim, hidden_dims, 1)
        self.value_net = _build_mlp(latent_dim, hidden_dims, 1)

    def forward(self, latent: Tensor, action_one_hot: Tensor) -> tuple[Tensor, Tensor, Tensor]:
        model_input = torch.cat([latent, action_one_hot], dim=-1)
        next_latent = latent + self.transition_net(model_input)
        reward = self.reward_net(model_input).squeeze(-1)
        value = self.value_net(next_latent).squeeze(-1)
        return next_latent, reward, value


class TDMPC2AuxConfig(LossConfig):
    rollout_horizon: int = Field(default=3, ge=1)
    hidden_dims: list[int] = Field(default_factory=lambda: [256, 256])
    learning_rate: float = Field(default=3e-4, gt=0)
    gradient_clip: float = Field(default=1.0, gt=0)
    consistency_coef: float = Field(default=1.0, ge=0.0)
    reward_coef: float = Field(default=0.25, ge=0.0)
    value_coef: float = Field(default=0.25, ge=0.0)
    representation_coef: float = Field(default=0.05, ge=0.0)

    def create(
        self,
        policy_assets: Any,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "TDMPC2AuxLoss":
        return TDMPC2AuxLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class TDMPC2AuxLoss(Loss):
    cfg: TDMPC2AuxConfig

    def __init__(
        self,
        policy_assets: Any,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: TDMPC2AuxConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        action_space = env.single_action_space
        if not hasattr(action_space, "n"):
            raise ValueError("TDMPC2AuxLoss requires a discrete env.single_action_space.n")
        self.num_primary_actions = int(action_space.n)
        self.num_vibe_actions = len(env.policy_env_info.vibe_action_names)
        self.action_dim = self.num_primary_actions + self.num_vibe_actions
        self.world_model: TDMPC2WorldModel | None = None
        self.world_model_opt: torch.optim.Optimizer | None = None
        self._latent_dim: int | None = None
        self._model_updates = 0
        self.register_state_attr("_model_updates")

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        return {"core"}

    def _ensure_world_model(self, latent_dim: int) -> None:
        if self.world_model is None:
            self.world_model = TDMPC2WorldModel(latent_dim, self.action_dim, self.cfg.hidden_dims).to(self.device)
            self.world_model_opt = torch.optim.Adam(self.world_model.parameters(), lr=self.cfg.learning_rate)
            self._latent_dim = latent_dim
            return

        if self._latent_dim != latent_dim:
            raise ValueError(
                f"TDMPC2AuxLoss latent dim changed from {self._latent_dim} to {latent_dim}; "
                "a single loss instance cannot serve multiple latent widths."
            )

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        minibatch = cast(TensorDict, shared_loss_data["sampled_mb"])

        latent = self._reshape_latent(policy_td["core"].to(dtype=torch.float32), minibatch)
        latent_dim = int(latent.shape[-1])
        self._ensure_world_model(latent_dim)

        actions = self._reshape_actions(minibatch["actions"], minibatch)
        vibe_actions = self._reshape_vibe_actions(minibatch)
        rewards = self._reshape_scalar(minibatch["rewards"], minibatch)
        returns = self._resolve_returns(shared_loss_data, minibatch)
        valid_transitions = self._valid_transition_mask(minibatch)

        model_loss, model_metrics = self._compute_rollout_loss(
            latent=latent.detach(),
            actions=actions,
            vibe_actions=vibe_actions,
            rewards=rewards,
            returns=returns,
            valid_transitions=valid_transitions,
        )
        self._optimize_world_model(model_loss)

        if self.cfg.representation_coef > 0:
            representation_loss, _ = self._compute_representation_loss(
                latent=latent,
                actions=actions,
                vibe_actions=vibe_actions,
                rewards=rewards,
                returns=returns,
                valid_transitions=valid_transitions,
            )
        else:
            representation_loss = self._zero()
        self._record_metrics(model_loss.detach(), representation_loss.detach(), model_metrics)
        return representation_loss, shared_loss_data, False

    def _resolve_returns(self, shared_loss_data: TensorDict, minibatch: TensorDict) -> Tensor:
        if "returns" in minibatch:
            return self._reshape_scalar(minibatch["returns"], minibatch)

        if "advantages" not in shared_loss_data or "values" not in minibatch:
            raise KeyError(
                "TDMPC2AuxLoss requires sampled_mb['returns'] or the pair "
                "shared_loss_data['advantages'] + sampled_mb['values']."
            )

        advantages = self._reshape_scalar(cast(Tensor, shared_loss_data["advantages"]), minibatch)
        values = self._reshape_scalar(minibatch["values"], minibatch)
        return advantages + values

    def _reshape_latent(self, latent: Tensor, minibatch: TensorDict) -> Tensor:
        segments, horizon = map(int, minibatch.batch_size)
        if latent.dim() == 2:
            return latent.view(segments, horizon, -1)
        if latent.dim() == 3 and latent.shape[:2] == (segments, horizon):
            return latent
        raise ValueError(
            "TDMPC2AuxLoss expected latent `core` aligned with minibatch dimensions; "
            f"got latent shape {tuple(latent.shape)} and minibatch shape {(segments, horizon)}."
        )

    def _reshape_actions(self, actions: Tensor, minibatch: TensorDict) -> Tensor:
        segments, horizon = map(int, minibatch.batch_size)
        if actions.dim() == 3:
            if actions.shape[-1] != 1:
                raise ValueError(f"TDMPC2AuxLoss expected scalar discrete actions, got shape {tuple(actions.shape)}.")
            actions = actions.squeeze(-1)
        if actions.shape != (segments, horizon):
            raise ValueError(f"TDMPC2AuxLoss expected actions shape {(segments, horizon)}, got {tuple(actions.shape)}.")
        return actions.to(device=self.device, dtype=torch.long)

    def _reshape_vibe_actions(self, minibatch: TensorDict) -> Tensor | None:
        if self.num_vibe_actions <= 0:
            return None
        if "vibe_actions" not in minibatch:
            raise KeyError(
                "TDMPC2AuxLoss requires sampled_mb['vibe_actions'] when the environment exposes vibe actions."
            )
        vibe_actions = cast(Tensor, minibatch["vibe_actions"])
        segments, horizon = map(int, minibatch.batch_size)
        if vibe_actions.dim() == 3:
            if vibe_actions.shape[-1] != 1:
                raise ValueError(
                    f"TDMPC2AuxLoss expected scalar discrete vibe_actions, got shape {tuple(vibe_actions.shape)}."
                )
            vibe_actions = vibe_actions.squeeze(-1)
        if vibe_actions.shape != (segments, horizon):
            raise ValueError(
                f"TDMPC2AuxLoss expected vibe_actions shape {(segments, horizon)}, got {tuple(vibe_actions.shape)}."
            )
        return vibe_actions.to(device=self.device, dtype=torch.long)

    def _reshape_scalar(self, values: Tensor, minibatch: TensorDict) -> Tensor:
        segments, horizon = map(int, minibatch.batch_size)
        if values.dim() == 3:
            if values.shape[-1] != 1:
                raise ValueError(f"TDMPC2AuxLoss expected scalar values, got shape {tuple(values.shape)}.")
            values = values.squeeze(-1)
        if values.shape != (segments, horizon):
            raise ValueError(f"TDMPC2AuxLoss expected scalar shape {(segments, horizon)}, got {tuple(values.shape)}.")
        return values.to(device=self.device, dtype=torch.float32)

    def _valid_transition_mask(self, minibatch: TensorDict) -> Tensor:
        segments, horizon = map(int, minibatch.batch_size)
        terminals = self._reshape_terminal_flags(minibatch["dones"], minibatch, key="dones").clone()
        terminals.logical_or_(self._reshape_terminal_flags(minibatch["truncateds"], minibatch, key="truncateds"))
        return ~terminals[:, :-1]

    def _reshape_terminal_flags(self, values: Tensor, minibatch: TensorDict, *, key: str) -> Tensor:
        segments, horizon = map(int, minibatch.batch_size)
        flags = values.to(device=self.device, dtype=torch.bool)
        if flags.dim() == 3:
            if flags.shape[-1] != 1:
                raise ValueError(
                    f"TDMPC2AuxLoss expected {key} shape {(segments, horizon, 1)} or {(segments, horizon)}"
                )
            flags = flags.squeeze(-1)
        if flags.shape != (segments, horizon):
            raise ValueError(f"TDMPC2AuxLoss expected {key} shape {(segments, horizon)}, got {tuple(flags.shape)}.")
        return flags

    def _one_hot_actions(self, actions: Tensor, vibe_actions: Tensor | None) -> Tensor:
        primary_one_hot = F.one_hot(actions, num_classes=self.num_primary_actions).to(dtype=torch.float32)
        if self.num_vibe_actions <= 0:
            return primary_one_hot
        assert vibe_actions is not None
        vibe_one_hot = F.one_hot(vibe_actions, num_classes=self.num_vibe_actions).to(dtype=torch.float32)
        return torch.cat((primary_one_hot, vibe_one_hot), dim=-1)

    def _compute_rollout_loss(
        self,
        *,
        latent: Tensor,
        actions: Tensor,
        vibe_actions: Tensor | None,
        rewards: Tensor,
        returns: Tensor,
        valid_transitions: Tensor,
    ) -> tuple[Tensor, dict[str, float]]:
        assert self.world_model is not None

        batch_size, time_steps, _ = latent.shape
        rollout_horizon = min(self.cfg.rollout_horizon, time_steps - 1)
        if rollout_horizon < 1:
            return self._zero(), self._zero_metrics()

        num_starts = time_steps - rollout_horizon
        current_latent = latent[:, :num_starts]
        rollout_mask = torch.ones((batch_size, num_starts), dtype=torch.bool, device=latent.device)

        consistency_loss = self._zero()
        reward_loss = self._zero()
        value_loss = self._zero()
        valid_fraction_total = 0.0
        used_steps = 0

        for step in range(rollout_horizon):
            rollout_mask = rollout_mask & valid_transitions[:, step : step + num_starts]
            if not bool(rollout_mask.any()):
                break

            action_step = actions[:, step : step + num_starts]
            vibe_action_step = None if vibe_actions is None else vibe_actions[:, step : step + num_starts]
            target_next = latent[:, step + 1 : step + 1 + num_starts].detach()
            target_reward = rewards[:, step : step + num_starts].detach()
            target_value = returns[:, step + 1 : step + 1 + num_starts].detach()

            predicted_next, predicted_reward, predicted_value = self.world_model(
                current_latent,
                self._one_hot_actions(action_step, vibe_action_step),
            )
            consistency_loss = consistency_loss + self._masked_mse(predicted_next, target_next, rollout_mask)
            reward_loss = reward_loss + self._masked_mse(predicted_reward, target_reward, rollout_mask)
            value_loss = value_loss + self._masked_mse(predicted_value, target_value, rollout_mask)
            valid_fraction_total += float(rollout_mask.float().mean().item())
            used_steps += 1
            current_latent = predicted_next

        if used_steps == 0:
            return self._zero(), self._zero_metrics()

        total_loss = (
            self.cfg.consistency_coef * consistency_loss
            + self.cfg.reward_coef * reward_loss
            + self.cfg.value_coef * value_loss
        ) / used_steps
        metrics = {
            "consistency_loss": float((consistency_loss / used_steps).item()),
            "reward_loss": float((reward_loss / used_steps).item()),
            "value_loss": float((value_loss / used_steps).item()),
            "valid_fraction": valid_fraction_total / used_steps,
        }
        return total_loss, metrics

    def _compute_representation_loss(
        self,
        *,
        latent: Tensor,
        actions: Tensor,
        vibe_actions: Tensor | None,
        rewards: Tensor,
        returns: Tensor,
        valid_transitions: Tensor,
    ) -> tuple[Tensor, dict[str, float]]:
        assert self.world_model is not None

        prior_requires_grad = [parameter.requires_grad for parameter in self.world_model.parameters()]
        for parameter in self.world_model.parameters():
            parameter.requires_grad_(False)
        try:
            representation_loss, metrics = self._compute_rollout_loss(
                latent=latent,
                actions=actions,
                vibe_actions=vibe_actions,
                rewards=rewards,
                returns=returns,
                valid_transitions=valid_transitions,
            )
        finally:
            for parameter, requires_grad in zip(self.world_model.parameters(), prior_requires_grad, strict=True):
                parameter.requires_grad_(requires_grad)
        return representation_loss * self.cfg.representation_coef, metrics

    def _optimize_world_model(self, model_loss: Tensor) -> None:
        assert self.world_model is not None
        assert self.world_model_opt is not None
        if not model_loss.requires_grad:
            return
        self.world_model_opt.zero_grad(set_to_none=True)
        model_loss.backward()
        torch.nn.utils.clip_grad_norm_(self.world_model.parameters(), self.cfg.gradient_clip)
        self.world_model_opt.step()
        self._model_updates += 1

    def _masked_mse(self, predicted: Tensor, target: Tensor, mask: Tensor) -> Tensor:
        weights = mask.to(device=predicted.device, dtype=predicted.dtype)
        if predicted.dim() == 3:
            weights = weights.unsqueeze(-1)
        denom = weights.sum()
        if predicted.dim() == 3:
            denom = denom * predicted.shape[-1]
        if denom <= 0:
            return self._zero()
        diff = (predicted - target).square() * weights
        return diff.sum() / denom

    def _record_metrics(self, model_loss: Tensor, representation_loss: Tensor, metrics: Mapping[str, float]) -> None:
        self.loss_tracker["tdmpc2_model_loss"].append(float(model_loss.item()))
        self.loss_tracker["tdmpc2_representation_loss"].append(float(representation_loss.item()))
        self.loss_tracker["tdmpc2_consistency_loss"].append(metrics["consistency_loss"])
        self.loss_tracker["tdmpc2_reward_loss"].append(metrics["reward_loss"])
        self.loss_tracker["tdmpc2_value_loss"].append(metrics["value_loss"])
        self.loss_tracker["tdmpc2_valid_fraction"].append(metrics["valid_fraction"])

    @staticmethod
    def _zero_metrics() -> dict[str, float]:
        return {
            "consistency_loss": 0.0,
            "reward_loss": 0.0,
            "value_loss": 0.0,
            "valid_fraction": 0.0,
        }

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        if self.world_model is not None:
            state["world_model"] = {key: value.cpu() for key, value in self.world_model.state_dict().items()}
        if self.world_model_opt is not None:
            optimizer_state = self.world_model_opt.state_dict()
            cpu_state: dict[str, Any] = {"state": {}, "param_groups": optimizer_state["param_groups"]}
            for key, value in optimizer_state["state"].items():
                cpu_state["state"][key] = {
                    sub_key: sub_value.cpu() if isinstance(sub_value, Tensor) else sub_value
                    for sub_key, sub_value in value.items()
                }
            state["world_model_opt"] = cpu_state
        if self._latent_dim is not None:
            state["_latent_dim"] = self._latent_dim
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        filtered_state = {key: value for key, value in state_dict.items() if key in self._state_attrs}
        missing, unexpected = super().load_state_dict(filtered_state, strict=False)

        has_world_model = "_latent_dim" in state_dict
        if has_world_model:
            self._ensure_world_model(int(state_dict["_latent_dim"]))
        if self.world_model is not None and "world_model" in state_dict:
            self.world_model.load_state_dict(state_dict["world_model"])
        if self.world_model_opt is not None and "world_model_opt" in state_dict:
            opt_state = state_dict["world_model_opt"]
            device_opt_state: dict[str, Any] = {"state": {}, "param_groups": opt_state["param_groups"]}
            for key, value in opt_state["state"].items():
                device_opt_state["state"][key] = {
                    sub_key: sub_value.to(self.device) if isinstance(sub_value, Tensor) else sub_value
                    for sub_key, sub_value in value.items()
                }
            self.world_model_opt.load_state_dict(device_opt_state)

        if strict:
            expected_keys = set(self._state_attrs)
            if has_world_model:
                expected_keys |= {"world_model", "world_model_opt", "_latent_dim"}
                missing = missing + [
                    key for key in ("world_model", "world_model_opt", "_latent_dim") if key not in state_dict
                ]
            unexpected = unexpected + [key for key in state_dict if key not in expected_keys]
            if missing or unexpected:
                missing_msg = f"Missing keys: {missing}" if missing else ""
                unexpected_msg = f"Unexpected keys: {unexpected}" if unexpected else ""
                separator = "; " if missing_msg and unexpected_msg else ""
                raise RuntimeError(f"Error loading TDMPC2AuxLoss state dict: {missing_msg}{separator}{unexpected_msg}")
        return missing, unexpected

from __future__ import annotations

from collections import OrderedDict
from typing import Any, Mapping, Optional

import torch
import torch.nn as nn
import torch.nn.functional as F
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor
from torch.nn.parallel import DistributedDataParallel as DDP
from torchrl.data import Composite

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment


def _build_mlp(input_dim: int, hidden_dims: list[int], output_dim: int) -> nn.Sequential:
    layers: list[nn.Module] = []
    current_dim = input_dim
    for hidden_dim in hidden_dims:
        layers.append(nn.Linear(current_dim, hidden_dim))
        layers.append(nn.ReLU())
        current_dim = hidden_dim
    layers.append(nn.Linear(current_dim, output_dim))
    return nn.Sequential(*layers)


class RNDLossConfig(LossConfig):
    """Latent-space random network distillation reward shaping."""

    embedding_key: str | None = "core"
    hidden_features: list[int] = Field(default_factory=lambda: [256, 256])
    target_dim: int = Field(default=128, gt=0)
    predictor_lr: float = Field(default=1e-3, gt=0)
    reward_scale: float = Field(default=0.05, ge=0)
    update_proportion: float = Field(default=1.0, gt=0, le=1.0)
    gradient_clip: float = Field(default=1.0, gt=0)
    normalize_rewards: bool = True
    reward_rms_alpha: float = Field(default=1e-3, gt=0, le=1.0)
    reward_rms_epsilon: float = Field(default=1e-6, gt=0)
    reward_rms_min_scale: float = Field(default=1e-3, gt=0)
    reward_clip: float | None = Field(default=5.0, gt=0)

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "RNDLoss":
        return RNDLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class RNDLoss(Loss):
    """RND bonus computed from current policy latents, with predictor-only updates."""

    cfg: RNDLossConfig

    _EMBEDDING_CANDIDATES = ("core", "actor_hidden", "obs_features", "values")

    __slots__ = (
        "predictor",
        "target",
        "predictor_opt",
        "input_dim",
        "reward_rms_sq",
        "reward_rms_updates",
    )

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: RNDLossConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.predictor: nn.Module | None = None
        self.target: nn.Module | None = None
        self.predictor_opt: torch.optim.Optimizer | None = None
        self.input_dim: int | None = None
        self.reward_rms_sq = torch.ones((), dtype=torch.float32, device=self.device)
        self.reward_rms_updates = torch.zeros((), dtype=torch.int64, device=self.device)
        self.register_state_attr("input_dim", "reward_rms_sq", "reward_rms_updates")

    def get_experience_spec(self) -> Composite:
        return Composite()

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        if self.cfg.embedding_key is not None:
            if policy_td is None or self.cfg.embedding_key in policy_td.keys(True):
                return {self.cfg.embedding_key}
            return set()
        if policy_td is None:
            return {"core"}
        for candidate in self._EMBEDDING_CANDIDATES:
            if candidate in policy_td.keys(True):
                return {candidate}
        return set()

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        student_td = td.get(self._primary_policy_name(), None)
        if student_td is None or "rewards" not in student_td:
            return

        embeddings = self._flatten_embeddings(self._get_embeddings(student_td).detach())
        raw_bonus = self._prediction_error(embeddings, context)
        bonus = self._normalize_bonus(raw_bonus, context) if self.cfg.normalize_rewards else raw_bonus
        rewards = student_td["rewards"].to(dtype=torch.float32)
        student_td["rewards"] = rewards + self.cfg.reward_scale * bonus.view_as(rewards)

        self.loss_tracker["rnd_bonus_raw"].append(float(raw_bonus.mean().item()))
        self.loss_tracker["rnd_bonus"].append(float(bonus.mean().item()))
        self.loss_tracker["rnd_reward_scale"].append(float(self.cfg.reward_scale))
        if self.cfg.normalize_rewards:
            reward_rms = torch.sqrt(self.reward_rms_sq + float(self.cfg.reward_rms_epsilon))
            self.loss_tracker["rnd_reward_rms"].append(float(reward_rms.item()))

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        _ = context, mb_idx
        policy_td = shared_loss_data["policy_td"]
        predictor_loss = self._update_predictor(
            self._flatten_embeddings(self._get_embeddings(policy_td).detach()),
            context,
        )
        if predictor_loss is not None:
            self.loss_tracker["rnd_predictor_loss"].append(float(predictor_loss.item()))
            self.loss_tracker["rnd_update_fraction"].append(float(self.cfg.update_proportion))
        return self._zero(), shared_loss_data, False

    def _get_embeddings(self, td: TensorDict) -> Tensor:
        key = self._resolve_embedding_key(td)
        return td[key].to(dtype=torch.float32)

    def _resolve_embedding_key(self, td: TensorDict) -> str:
        if self.cfg.embedding_key is not None:
            if self.cfg.embedding_key not in td.keys(True):
                raise KeyError(f"RNDLoss expected policy_td['{self.cfg.embedding_key}']")
            return self.cfg.embedding_key
        for candidate in self._EMBEDDING_CANDIDATES:
            if candidate in td.keys(True):
                return candidate
        raise KeyError(f"RNDLoss could not find an embedding key in policy_td. Tried {self._EMBEDDING_CANDIDATES}.")

    def _flatten_embeddings(self, embeddings: Tensor) -> Tensor:
        if embeddings.dim() == 1:
            return embeddings.unsqueeze(0)
        return embeddings.reshape(-1, embeddings.shape[-1])

    def _prediction_error(self, embeddings: Tensor, context: ComponentContext | None = None) -> Tensor:
        self._ensure_networks(int(embeddings.shape[-1]), context)
        predictor = self._predictor_module()
        assert self.target is not None
        with torch.no_grad():
            predictor_output = predictor(embeddings)
            target_output = self.target(embeddings)
            return F.mse_loss(predictor_output, target_output, reduction="none").mean(dim=-1)

    def _normalize_bonus(self, raw_bonus: Tensor, context: ComponentContext | None = None) -> Tensor:
        bonus_f32 = raw_bonus.to(dtype=torch.float32)
        with torch.no_grad():
            batch_sq_mean = self._reward_rms_batch_sq_mean(bonus_f32, context)
            if batch_sq_mean is None:
                return bonus_f32
            if int(self.reward_rms_updates.item()) == 0:
                self.reward_rms_sq.copy_(batch_sq_mean)
            else:
                self.reward_rms_sq.lerp_(batch_sq_mean, float(self.cfg.reward_rms_alpha))
            self.reward_rms_updates.add_(1)
            scale = torch.sqrt(self.reward_rms_sq + float(self.cfg.reward_rms_epsilon)).clamp_min(
                float(self.cfg.reward_rms_min_scale)
            )

        normalized = bonus_f32 / scale
        if self.cfg.reward_clip is not None:
            normalized = normalized.clamp(max=float(self.cfg.reward_clip))
        return normalized

    def _reward_rms_batch_sq_mean(
        self,
        bonus_f32: Tensor,
        context: ComponentContext | None = None,
    ) -> Tensor | None:
        _ = context
        batch_sq_sum = bonus_f32.pow(2).sum()
        batch_count = bonus_f32.new_tensor(float(bonus_f32.numel()))

        if float(batch_count.item()) <= 0.0:
            return None
        return batch_sq_sum / batch_count

    def _update_predictor(self, embeddings: Tensor, context: ComponentContext | None = None) -> Tensor | None:
        self._ensure_networks(int(embeddings.shape[-1]), context)
        assert self.predictor is not None
        predictor = self.predictor
        assert self.target is not None
        assert self.predictor_opt is not None

        self.predictor_opt.zero_grad()
        predictor_output = predictor(embeddings)
        with torch.no_grad():
            target_output = self.target(embeddings)

        loss_per_example = F.mse_loss(predictor_output, target_output, reduction="none").mean(dim=-1)
        if self.cfg.update_proportion >= 1.0:
            mask = torch.ones_like(loss_per_example)
        else:
            mask = (torch.rand(loss_per_example.shape, device=loss_per_example.device) < self.cfg.update_proportion).to(
                dtype=loss_per_example.dtype
            )

        mask_sum = mask.sum()
        distributed = getattr(context, "distributed", None) if context is not None else None
        if distributed is not None and distributed.is_distributed:
            distributed.all_reduce(mask_sum)
        if float(mask_sum.item()) <= 0.0:
            return None

        loss = (loss_per_example * mask).sum() / mask_sum.clamp_min(1.0)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(predictor.parameters(), float(self.cfg.gradient_clip))
        self.predictor_opt.step()
        return loss.detach()

    def _ensure_networks(self, input_dim: int, context: ComponentContext | None = None) -> None:
        if self.predictor is not None and self.target is not None:
            if self.input_dim != input_dim:
                raise RuntimeError(f"RNDLoss input_dim changed from {self.input_dim} to {input_dim}")
            return

        ctx = context or self._context
        distributed = getattr(ctx, "distributed", None)
        self.input_dim = input_dim
        predictor = _build_mlp(input_dim, self.cfg.hidden_features, self.cfg.target_dim).to(self.device)
        self.target = _build_mlp(input_dim, self.cfg.hidden_features, self.cfg.target_dim).to(self.device)
        for param in self.target.parameters():
            param.requires_grad = False
        if distributed is not None and distributed.is_distributed:
            self._broadcast_module(self.target)
            predictor = DDP(
                predictor,
                device_ids=[distributed.config.local_rank],
                output_device=distributed.config.local_rank,
            )
        self.predictor = predictor
        self.predictor_opt = torch.optim.Adam(self.predictor.parameters(), lr=float(self.cfg.predictor_lr))

    def _predictor_module(self) -> nn.Module:
        assert self.predictor is not None
        return self.predictor.module if isinstance(self.predictor, DDP) else self.predictor

    def _broadcast_module(self, module: nn.Module) -> None:
        if not torch.distributed.is_initialized():
            return
        for param in module.parameters():
            torch.distributed.broadcast(param.data, src=0)
        for buffer in module.buffers():
            torch.distributed.broadcast(buffer.data, src=0)

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        if self.predictor is None or self.target is None or self.predictor_opt is None:
            return state

        predictor = self._predictor_module()
        state["predictor"] = {key: value.detach().cpu() for key, value in predictor.state_dict().items()}
        state["target"] = {key: value.detach().cpu() for key, value in self.target.state_dict().items()}

        opt_state = self.predictor_opt.state_dict()
        cpu_opt_state: dict[str, Any] = {"state": {}, "param_groups": opt_state["param_groups"]}
        for key, value in opt_state["state"].items():
            cpu_opt_state["state"][key] = {
                sub_key: sub_value.detach().cpu() if isinstance(sub_value, Tensor) else sub_value
                for sub_key, sub_value in value.items()
            }
        state["predictor_opt"] = cpu_opt_state
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        missing, unexpected = super().load_state_dict(
            {key: value for key, value in state_dict.items() if key in self._state_attrs},
            strict=False,
        )

        if self.input_dim is not None:
            self._ensure_networks(int(self.input_dim))

        if "predictor" in state_dict:
            predictor = self._predictor_module()
            predictor.load_state_dict(state_dict["predictor"])
        elif strict:
            missing.append("predictor")

        if "target" in state_dict:
            assert self.target is not None
            self.target.load_state_dict(state_dict["target"])
        elif strict:
            missing.append("target")

        if "predictor_opt" in state_dict:
            assert self.predictor_opt is not None
            opt_state = state_dict["predictor_opt"]
            device_opt_state: dict[str, Any] = {"state": {}, "param_groups": opt_state["param_groups"]}
            for key, value in opt_state["state"].items():
                device_opt_state["state"][key] = {
                    sub_key: sub_value.to(self.device) if isinstance(sub_value, Tensor) else sub_value
                    for sub_key, sub_value in value.items()
                }
            self.predictor_opt.load_state_dict(device_opt_state)
        elif strict:
            missing.append("predictor_opt")

        tracked_keys = set(self._state_attrs) | {"predictor", "target", "predictor_opt"}
        unexpected.extend(key for key in state_dict if key not in tracked_keys and key not in unexpected)
        if strict and (missing or unexpected):
            missing_msg = f"Missing keys: {missing}" if missing else ""
            unexpected_msg = f"Unexpected keys: {unexpected}" if unexpected else ""
            separator = "; " if missing_msg and unexpected_msg else ""
            raise RuntimeError(f"Error loading loss state dict: {missing_msg}{separator}{unexpected_msg}")
        return missing, unexpected

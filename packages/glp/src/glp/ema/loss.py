from __future__ import annotations

import copy
from collections import OrderedDict
from typing import Any, Mapping, Protocol, cast

import torch
import torch.nn as nn
from pydantic import Field
from torch import Tensor
from torch.nn import functional as F

from glp.core.loss import Loss, LossConfig, LossStepResult, LossTrainInput

__all__ = ["EMALoss", "EMALossConfig"]


class EMALossConfig(LossConfig):
    decay: float = Field(ge=0, le=1.0)
    loss_coef: float = Field(ge=0, le=1.0)
    prediction_key: str = "EMA_pred_output_2"
    batch_key: str = "batch"
    bptt_key: str = "bptt"
    mse_metric_key: str = "EMA_mse_loss"


class _SupportsAgentExperienceSpec(Protocol):
    def get_agent_experience_spec(self) -> Any: ...


class EMALoss(Loss):
    __slots__ = ("target_model",)

    cfg: EMALossConfig

    def __init__(
        self,
        *,
        device: torch.device,
        cfg: EMALossConfig,
        policy: nn.Module | None = None,
    ) -> None:
        super().__init__(device=device, cfg=cfg, policy=policy)
        self.target_model: nn.Module | None = None

    def required_policy_output_keys(self) -> set[str]:
        return {self.cfg.prediction_key}

    def run_train(self, step: LossTrainInput, context) -> LossStepResult:
        self._ensure_target_model()
        self.update_target_model()

        batch_size, time_steps = step.train_td.batch_size
        train_td = step.train_td.reshape(batch_size * time_steps)
        pred_flat: Tensor = train_td[self.cfg.prediction_key].to(dtype=torch.float32)

        total = batch_size * time_steps
        sequence_metadata = {
            self.cfg.batch_key: torch.full((total,), batch_size, dtype=torch.long, device=pred_flat.device),
            self.cfg.bptt_key: torch.full((total,), time_steps, dtype=torch.long, device=pred_flat.device),
        }
        for key, value in sequence_metadata.items():
            train_td.set(key, value)

        policy_spec = cast(_SupportsAgentExperienceSpec, self.policy).get_agent_experience_spec()
        target_td = train_td.select(*policy_spec.keys(include_nested=True)).clone()
        for key, value in sequence_metadata.items():
            target_td.set(key, value)

        with torch.no_grad():
            target_model = cast(nn.Module, self.target_model)
            target_td = target_model(target_td)
            target_pred_flat: Tensor = target_td[self.cfg.prediction_key].to(dtype=torch.float32)

        loss = F.mse_loss(pred_flat, target_pred_flat) * self.cfg.loss_coef
        return LossStepResult(
            loss=loss,
            shared_td=step.shared_td,
            metrics={self.cfg.mse_metric_key: float(loss.item())},
        )

    def update_target_model(self) -> None:
        self._ensure_target_model()
        source_policy = cast(nn.Module, self.policy)
        target_model = cast(nn.Module, self.target_model)

        with torch.no_grad():
            for target_param, online_param in zip(
                target_model.parameters(),
                source_policy.parameters(),
                strict=True,
            ):
                target_param.lerp_(online_param, 1 - self.cfg.decay)

    def _ensure_target_model(self) -> None:
        if self.target_model is not None:
            return

        source_policy = cast(nn.Module, self.policy)
        self.target_model = copy.deepcopy(source_policy).to(self.device)
        self.target_model.train(source_policy.training)
        for param in self.target_model.parameters():
            param.requires_grad = False

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        if self.target_model is not None:
            state["target_model"] = {
                key: value.detach().clone().cpu() for key, value in self.target_model.state_dict().items()
            }
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        base_state = {key: value for key, value in state_dict.items() if key != "target_model"}
        missing_keys, unexpected_keys = super().load_state_dict(base_state, strict=False)

        if "target_model" in state_dict:
            self._ensure_target_model()
            target_model = cast(nn.Module, self.target_model)
            target_missing, target_unexpected = target_model.load_state_dict(
                state_dict["target_model"],
                strict=False,
            )
            missing_keys.extend(f"target_model.{key}" for key in target_missing)
            unexpected_keys.extend(f"target_model.{key}" for key in target_unexpected)
        elif strict:
            missing_keys.append("target_model")

        if strict and (missing_keys or unexpected_keys):
            missing_msg = f"Missing keys: {missing_keys}" if missing_keys else ""
            unexpected_msg = f"Unexpected keys: {unexpected_keys}" if unexpected_keys else ""
            separator = "; " if missing_msg and unexpected_msg else ""
            raise RuntimeError(f"Error loading loss state dict: {missing_msg}{separator}{unexpected_msg}")

        return missing_keys, unexpected_keys

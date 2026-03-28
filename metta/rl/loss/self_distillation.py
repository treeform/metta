from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING, Any, Mapping, Optional, cast

import torch
import torch.nn.functional as F
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor

from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment
from metta.rl.utils import forward_policy_for_training

if TYPE_CHECKING:
    from metta.rl.trainer_config import TrainerConfig


class SelfDistillationConfig(LossConfig):
    ema_decay: float = Field(default=0.999, ge=0.0, le=1.0)
    temperature: float = Field(default=2.0, gt=0.0)
    action_loss_coef: float = Field(default=0.1, ge=0.0)
    value_loss_coef: float = Field(default=0.05, ge=0.0)

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: "TrainerConfig",
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "SelfDistillationLoss":
        return SelfDistillationLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class SelfDistillationLoss(Loss):
    cfg: SelfDistillationConfig

    __slots__ = ("target_model", "_pending_target_update_mb_idx", "_target_policy_name")

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: "TrainerConfig",
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: SelfDistillationConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.target_model = None
        self._pending_target_update_mb_idx: int | None = None
        self._target_policy_name: str | None = None

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        keys = {"logits", "values"}
        if policy_td is None or "vibe_logits" in policy_td:
            keys.add("vibe_logits")
        return keys

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        self._ensure_target_model(context)

        minibatch = cast(TensorDict, shared_loss_data["sampled_mb"])
        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        if minibatch.batch_size.numel() == 0:
            return self._zero(), shared_loss_data, False

        assert self.target_model is not None
        with torch.no_grad():
            teacher_td = forward_policy_for_training(
                self.target_model,
                minibatch,
                self.policy.get_agent_experience_spec(),
            )

        student_logits = policy_td["logits"].reshape(-1, policy_td["logits"].shape[-1]).to(dtype=torch.float32)
        teacher_logits = teacher_td["logits"].reshape(-1, teacher_td["logits"].shape[-1]).to(dtype=torch.float32)
        action_loss = self._distill_logits(student_logits=student_logits, teacher_logits=teacher_logits)

        student_values = policy_td["values"].reshape(-1).to(dtype=torch.float32)
        teacher_values = teacher_td["values"].reshape(-1).to(dtype=torch.float32)
        value_loss = F.mse_loss(student_values, teacher_values.detach())

        vibe_action_loss = self._zero()
        if "vibe_logits" in policy_td and "vibe_logits" in teacher_td:
            student_vibe_logits = (
                policy_td["vibe_logits"].reshape(-1, policy_td["vibe_logits"].shape[-1]).to(dtype=torch.float32)
            )
            teacher_vibe_logits = (
                teacher_td["vibe_logits"].reshape(-1, teacher_td["vibe_logits"].shape[-1]).to(dtype=torch.float32)
            )
            vibe_action_loss = self._distill_logits(
                student_logits=student_vibe_logits,
                teacher_logits=teacher_vibe_logits,
            )

        total_action_loss = action_loss + vibe_action_loss
        loss = total_action_loss * self.cfg.action_loss_coef + value_loss * self.cfg.value_loss_coef

        self.loss_tracker["sd_action_loss"].append(float(action_loss.item()))
        self.loss_tracker["sd_value_loss"].append(float(value_loss.item()))
        self.loss_tracker["sd_vibe_action_loss"].append(float(vibe_action_loss.item()))
        self.loss_tracker["sd_action_loss_coef"].append(float(self.cfg.action_loss_coef))
        self.loss_tracker["sd_value_loss_coef"].append(float(self.cfg.value_loss_coef))

        self._pending_target_update_mb_idx = mb_idx
        return loss, shared_loss_data, False

    def on_mb_end(self, context: ComponentContext | None, mb_idx: int) -> None:
        super().on_mb_end(context, mb_idx)
        if self._pending_target_update_mb_idx != mb_idx:
            return
        self._update_target_model()
        self._pending_target_update_mb_idx = None

    def _distill_logits(self, *, student_logits: Tensor, teacher_logits: Tensor) -> Tensor:
        teacher_log_probs = F.log_softmax(teacher_logits / self.cfg.temperature, dim=-1).detach()
        student_log_probs = F.log_softmax(student_logits / self.cfg.temperature, dim=-1)
        student_probs = student_log_probs.exp()
        return (self.cfg.temperature**2) * (
            (student_probs * (student_log_probs - teacher_log_probs)).sum(dim=-1).mean()
        )

    def _ensure_target_model(self, context: ComponentContext | None = None) -> None:
        self._ensure_context(context)
        self._target_policy_name = self._primary_policy_name()
        if self.target_model is not None:
            return
        self.target_model = self._clone_primary_policy()
        self.target_model.eval()
        for param in self.target_model.parameters():
            param.requires_grad = False

    def _clone_primary_policy(self) -> Any:
        if self._target_policy_name is None:
            raise RuntimeError("SelfDistillationLoss cannot clone the primary policy before resolving its name")

        source_policy = self.policy_assets.get(self._target_policy_name)
        policy_cfg = self.policy_assets.get_config(self._target_policy_name)
        policy_architecture = policy_cfg.architecture
        if policy_architecture is None:
            raise RuntimeError(
                f"SelfDistillationLoss requires a policy architecture to clone '{self._target_policy_name}'"
            )

        target_model = policy_architecture.make_policy(source_policy.policy_env_info).to(self.device)
        target_model.load_state_dict(source_policy.state_dict())
        target_model.initialize_to_environment(source_policy.policy_env_info, self.device)
        return target_model

    def _update_target_model(self) -> None:
        if self.target_model is None:
            return
        if self._target_policy_name is None:
            raise RuntimeError("SelfDistillationLoss cannot update EMA target before resolving the primary policy")
        online_policy = self.policy_assets.get(self._target_policy_name)
        with torch.no_grad():
            for target_param, online_param in zip(
                self.target_model.parameters(),
                online_policy.parameters(),
                strict=False,
            ):
                target_param.data = (
                    self.cfg.ema_decay * target_param.data + (1 - self.cfg.ema_decay) * online_param.data
                )
            for target_buf, online_buf in zip(self.target_model.buffers(), online_policy.buffers(), strict=False):
                target_buf.copy_(online_buf)

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        if self.target_model is not None:
            state["target_model"] = {name: tensor.cpu() for name, tensor in self.target_model.state_dict().items()}
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        missing, unexpected = super().load_state_dict(
            {key: value for key, value in state_dict.items() if key in self._state_attrs},
            strict=False,
        )

        if "target_model" in state_dict:
            self._ensure_target_model()
            assert self.target_model is not None
            self.target_model.load_state_dict(state_dict["target_model"])
        elif strict:
            missing.append("target_model")

        return missing, unexpected

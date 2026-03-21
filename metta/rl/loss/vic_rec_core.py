from __future__ import annotations

from collections import OrderedDict
from typing import TYPE_CHECKING, Any, Mapping, Optional, cast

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

if TYPE_CHECKING:
    from metta.rl.trainer_config import TrainerConfig

# Hardcoded VICReg paper constants (Bardes et al., 2022 §3.2).
# Not exposed as config fields -- these are not experimental variables.
_VAR_COEF: float = 25.0
_COV_COEF: float = 1.0
_CORE_COEF: float = 1.0
_VICREG_GAMMA: float = 1.0


def _two_layer_mlp(input_dim: int, output_dim: int, ratio: int) -> nn.Sequential:
    hidden_dim = max(1, int(input_dim) * int(ratio))
    return nn.Sequential(
        nn.Linear(input_dim, hidden_dim),
        nn.LayerNorm(hidden_dim),
        nn.SiLU(),
        nn.Linear(hidden_dim, output_dim),
    )


class VICRecCorePredictor(nn.Module):
    def __init__(self, *, core_dim: int, lstm_width: int, output_bins: int, mlp_ratio: int) -> None:
        super().__init__()
        self.h0_mlp = _two_layer_mlp(core_dim, lstm_width, mlp_ratio)
        self.c0_mlp = _two_layer_mlp(core_dim, lstm_width, mlp_ratio)
        self.lstm = nn.LSTMCell(input_size=core_dim, hidden_size=lstm_width)
        self.return_head = _two_layer_mlp(lstm_width, output_bins, mlp_ratio)
        self.core_head = _two_layer_mlp(lstm_width, core_dim, mlp_ratio)

    def forward(self, core: Tensor, n_steps: int) -> tuple[Tensor, Tensor]:
        h = self.h0_mlp(core)
        c = self.c0_mlp(core)
        logits: list[Tensor] = []
        pred_cores: list[Tensor] = []
        for _ in range(n_steps):
            h, c = self.lstm(core, (h, c))
            logits.append(self.return_head(h))
            pred_cores.append(self.core_head(h))
        return torch.stack(logits, dim=1), torch.stack(pred_cores, dim=1)


class VICRecCoreLossConfig(LossConfig):
    unroll_steps: int = Field(default=4, ge=1)
    lstm_width: int = Field(default=64, ge=1)
    output_bins: int = Field(default=51, ge=2)
    mlp_ratio: int = Field(default=4, ge=1)
    support_min: float = Field(default=-20.0)
    support_max: float = Field(default=20.0)
    loss_coef: float = Field(default=0.001, ge=0)

    def create(
        self,
        policy_assets: Any,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "VICRecCoreLoss":
        return VICRecCoreLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class VICRecCoreLoss(Loss):
    cfg: VICRecCoreLossConfig

    __slots__ = ("core_dim", "predictor", "support", "_saved_predictor_state")

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: "TrainerConfig",
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: VICRecCoreLossConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.core_dim = 0
        self.predictor: VICRecCorePredictor | DDP | None = None
        self.support: Tensor | None = None
        self._saved_predictor_state: dict | None = None
        self.register_state_attr("core_dim")

    def state_dict(self) -> OrderedDict[str, Any]:
        state = super().state_dict()
        if self.predictor is not None:
            raw = self.predictor.module if isinstance(self.predictor, DDP) else self.predictor
            state["predictor"] = {k: v.cpu() for k, v in raw.state_dict().items()}
        return state

    def load_state_dict(self, state_dict: Mapping[str, Any], *, strict: bool = True) -> tuple[list[str], list[str]]:
        missing, unexpected = super().load_state_dict(
            {k: v for k, v in state_dict.items() if k in self._state_attrs},
            strict=False,
        )
        if "predictor" in state_dict:
            self._saved_predictor_state = state_dict["predictor"]
        elif strict:
            missing.append("predictor")
        return missing, unexpected

    def get_experience_spec(self) -> Composite:
        return Composite()

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        return {"core"}

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        minibatch = cast(TensorDict, shared_loss_data["sampled_mb"])
        if minibatch.batch_size.numel() == 0:
            return self._zero(), shared_loss_data, False

        if "returns" not in minibatch:
            raise RuntimeError(
                "VICRecCoreLoss requires sampled_mb['returns'] to build distributional return targets. "
                "Ensure a critic loss writes returns before VICRecCoreLoss runs."
            )

        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        core = policy_td["core"].to(dtype=torch.float32)
        if core.dim() != 3:
            raise RuntimeError(
                f"VICRecCoreLoss expected policy_td['core'] to be rank-3 [B, T, H], got {tuple(core.shape)}"
            )

        returns = self._scalar_time_series(minibatch["returns"])
        dones = self._done_mask(minibatch)
        if returns.dim() != 2:
            raise RuntimeError(f"VICRecCoreLoss expected returns to be rank-2 [B, T], got {tuple(returns.shape)}")
        if dones.dim() != 2:
            raise RuntimeError(f"VICRecCoreLoss expected done mask to be rank-2 [B, T], got {tuple(dones.shape)}")

        bptt = core.shape[1]
        if bptt <= 1:
            return self._zero(), shared_loss_data, False

        unroll = min(int(self.cfg.unroll_steps), bptt - 1)
        if unroll <= 0:
            return self._zero(), shared_loss_data, False

        self._ensure_predictor(core_dim=int(core.shape[-1]), context=context)

        start_steps = bptt - unroll
        batch_size = core.shape[0]

        core_start = core[:, :start_steps, :]
        logits, pred_cores_flat = self._predictor()(
            core_start.reshape(batch_size * start_steps, self.core_dim),
            unroll,
        )
        # logits: [B*start_steps, unroll, output_bins]
        # pred_cores_flat: [B*start_steps, unroll, core_dim]
        logits = logits.reshape(batch_size, start_steps, unroll, self.cfg.output_bins)
        pred_cores = pred_cores_flat.reshape(batch_size, start_steps, unroll, self.core_dim)

        # --- Distributional reward CE loss (identical to AdaWorld) ---
        target_returns = torch.stack(
            [returns[:, step : step + start_steps] for step in range(1, unroll + 1)],
            dim=2,
        ).to(dtype=logits.dtype)
        target_dist = self._returns_to_two_hot(target_returns)

        valid_mask = self._build_valid_mask(dones, start_steps=start_steps, n_steps=unroll, dtype=logits.dtype)
        if not bool(valid_mask.any()):
            return self._zero(), shared_loss_data, False

        valid_target_returns = target_returns.masked_select(valid_mask.to(dtype=torch.bool))
        valid_target_returns_f32 = valid_target_returns.to(dtype=torch.float32)
        target_reward_mean = valid_target_returns_f32.mean()

        log_probs = F.log_softmax(logits, dim=-1)
        cross_entropy = -(target_dist * log_probs).sum(dim=-1)
        denom = valid_mask.sum().clamp(min=1.0)
        reward_ce_loss = (cross_entropy * valid_mask).sum() / denom

        # --- Core cosine regression loss ---
        # target_cores[B, start_steps, unroll, core_dim]: actual core at each future step
        target_cores = torch.stack(
            [core[:, step : step + start_steps, :] for step in range(1, unroll + 1)],
            dim=2,
        )
        # valid_mask is [B, start_steps, unroll]; expand for cosine similarity computation
        valid_mask_bool = valid_mask.to(dtype=torch.bool)
        # pred_cores[valid_mask_bool]: [N_valid, core_dim]
        pred_cores_valid = pred_cores[valid_mask_bool]
        target_cores_valid = target_cores[valid_mask_bool].detach()
        cos_sim = F.cosine_similarity(pred_cores_valid, target_cores_valid, dim=-1)
        core_cos = (2.0 - 2.0 * cos_sim).mean()

        # --- VICReg regularization on predicted core vectors ---
        # Z: [N_valid, core_dim]
        Z = pred_cores_valid
        N = Z.shape[0]
        if N >= 2:
            # Variance term: penalise std below gamma=1.0
            std_per_dim = Z.std(dim=0)  # [H]
            var_loss = F.relu(_VICREG_GAMMA - std_per_dim).mean()

            # Covariance term: penalise off-diagonal entries
            H = Z.shape[1]
            Z_centered = Z - Z.mean(dim=0)
            cov = (Z_centered.T @ Z_centered) / (N - 1)  # [H, H]
            off_diag = ~torch.eye(H, dtype=torch.bool, device=Z.device)
            cov_loss = cov[off_diag].pow(2).sum() / H
        else:
            var_loss = self._zero()
            cov_loss = self._zero()

        # --- Combine ---
        total_loss = self.cfg.loss_coef * (
            reward_ce_loss + _CORE_COEF * core_cos + _VAR_COEF * var_loss + _COV_COEF * cov_loss
        )

        self.loss_tracker["vic_rec_core_loss"].append(float(total_loss.item()))
        self.loss_tracker["vic_rec_core_reward_ce"].append(float(reward_ce_loss.item()))
        self.loss_tracker["vic_rec_core_core_cos"].append(float(core_cos.item()))
        self.loss_tracker["vic_rec_core_var_loss"].append(float(var_loss.item()))
        self.loss_tracker["vic_rec_core_cov_loss"].append(float(cov_loss.item()))
        self.loss_tracker["vic_rec_core_valid_fraction"].append(float(valid_mask.mean().item()))
        self.loss_tracker["vic_rec_core_target_reward_mean"].append(float(target_reward_mean.item()))

        return total_loss, shared_loss_data, False

    def _ensure_predictor(self, *, core_dim: int, context: ComponentContext) -> None:
        if self.predictor is not None:
            if core_dim != self.core_dim:
                raise RuntimeError(
                    f"VICRecCoreLoss core dim changed from {self.core_dim} to {core_dim}; checkpoint is incompatible."
                )
            return

        if self.cfg.support_max <= self.cfg.support_min:
            raise ValueError("VICRecCoreLossConfig requires support_max > support_min")

        self.core_dim = core_dim
        predictor = VICRecCorePredictor(
            core_dim=core_dim,
            lstm_width=int(self.cfg.lstm_width),
            output_bins=int(self.cfg.output_bins),
            mlp_ratio=int(self.cfg.mlp_ratio),
        ).to(self.device)
        self.support = torch.linspace(
            self.cfg.support_min,
            self.cfg.support_max,
            self.cfg.output_bins,
            device=self.device,
            dtype=torch.float32,
        )

        if self._saved_predictor_state is not None:
            predictor.load_state_dict(self._saved_predictor_state)
            self._saved_predictor_state = None

        self.policy.optimizer.add_param_group({"params": predictor.parameters()})
        if context.distributed.is_distributed:
            predictor = DDP(
                predictor,
                device_ids=[context.distributed.config.local_rank],
                output_device=context.distributed.config.local_rank,
            )
        self.predictor = predictor

    def _predictor(self) -> VICRecCorePredictor | DDP:
        if self.predictor is None:
            raise RuntimeError("VICRecCoreLoss predictor has not been initialized")
        return self.predictor

    def prepare_for_optimizer_restore(self, context: ComponentContext) -> None:
        if self.predictor is not None or self._saved_predictor_state is None:
            return
        if self.core_dim <= 0:
            raise RuntimeError("VICRecCoreLoss cannot restore predictor without a saved core_dim")
        self._ensure_predictor(core_dim=self.core_dim, context=context)

    def _returns_to_two_hot(self, returns: Tensor) -> Tensor:
        if self.support is None:
            raise RuntimeError("VICRecCoreLoss support is not initialized")

        support = self.support
        min_value = float(support[0].item())
        max_value = float(support[-1].item())
        num_bins = int(support.shape[0])
        bin_width = (max_value - min_value) / float(num_bins - 1)

        clipped = returns.clamp(min=min_value, max=max_value)
        scaled = (clipped - min_value) / bin_width
        lower_idx = torch.floor(scaled).long()
        upper_idx = torch.clamp(lower_idx + 1, max=num_bins - 1)

        upper_weight = scaled - lower_idx.to(dtype=returns.dtype)
        lower_weight = 1.0 - upper_weight

        same_bin = lower_idx == upper_idx
        lower_weight = torch.where(same_bin, torch.ones_like(lower_weight), lower_weight)
        upper_weight = torch.where(same_bin, torch.zeros_like(upper_weight), upper_weight)

        target = torch.zeros(*returns.shape, num_bins, device=returns.device, dtype=returns.dtype)
        target.scatter_add_(-1, lower_idx.unsqueeze(-1), lower_weight.unsqueeze(-1))
        target.scatter_add_(-1, upper_idx.unsqueeze(-1), upper_weight.unsqueeze(-1))
        return target

    def _build_valid_mask(self, dones: Tensor, *, start_steps: int, n_steps: int, dtype: torch.dtype) -> Tensor:
        valid = (~dones[:, :start_steps]).to(dtype=dtype)
        masks = [valid]
        for step in range(1, n_steps):
            valid = valid * (~dones[:, step : step + start_steps]).to(dtype=dtype)
            masks.append(valid)
        return torch.stack(masks, dim=2)

    @staticmethod
    def _scalar_time_series(value: Tensor) -> Tensor:
        if value.dim() == 3 and value.shape[-1] == 1:
            return value.squeeze(-1).to(dtype=torch.float32)
        return value.to(dtype=torch.float32)

    def _done_mask(self, minibatch: TensorDict) -> Tensor:
        dones = self._scalar_time_series(minibatch["dones"]) > 0.5
        truncateds = self._scalar_time_series(minibatch["truncateds"]) > 0.5
        return torch.logical_or(dones, truncateds)

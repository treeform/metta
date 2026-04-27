from typing import Any

import torch
from glp.ema import EMALoss as PortableEMALoss
from glp.ema import EMALossConfig as PortableEMALossConfig
from pydantic import Field

from metta.agent.policy import DistributedPolicy
from metta.rl.loss.loss import LossConfig
from metta.rl.loss.portable_config_resolver import resolve_portable_cfg
from metta.rl.loss.portable_wrapper import PortableLossWrapper


class EMAConfig(LossConfig):
    decay: float = Field(default=0.995, ge=0, le=1.0)
    loss_coef: float = Field(default=1.0, ge=0, le=1.0)
    prediction_key: str = "EMA_pred_output_2"
    batch_key: str = "batch"
    bptt_key: str = "bptt"
    mse_metric_key: str = "EMA_mse_loss"

    def create(
        self,
        policy_assets: Any,
        trainer_cfg: Any,
        vec_env: Any,
        device: torch.device,
        instance_name: str,
    ) -> PortableLossWrapper:
        """Create EMA loss instance."""
        portable_cfg = PortableEMALossConfig(
            decay=self.decay,
            loss_coef=self.loss_coef,
            prediction_key=self.prediction_key,
            batch_key=self.batch_key,
            bptt_key=self.bptt_key,
            mse_metric_key=self.mse_metric_key,
        )
        return PortableLossWrapper(
            policy_assets,
            trainer_cfg,
            vec_env,
            device,
            instance_name,
            self,
            portable_loss=PortableEMALoss(device=device, cfg=portable_cfg),
            portable_base_cfg=portable_cfg,
            portable_cfg_resolver=resolve_portable_cfg,
            policy_adapter=lambda policy: policy.module if isinstance(policy, DistributedPolicy) else policy,
        )

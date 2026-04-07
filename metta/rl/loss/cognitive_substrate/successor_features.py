from __future__ import annotations

from typing import Any, Optional, cast

import torch
from cortex.cognitive_substrate import (
    SuccessorPredictionResult,
    compute_successor_intrinsic_bonus,
    compute_successor_prediction_loss,
    compute_successor_reward_reconstruction_loss,
    update_prev_predicted_successor_state_,
    update_prev_successor_state_,
)
from pydantic import Field, model_validator
from tensordict import TensorDict
from torch import Tensor
from torchrl.data import Composite, UnboundedContinuous

from metta.agent.policies.cognitive_substrate import (
    SUCCESSOR_H_KEY,
    SUCCESSOR_PHI_KEY,
    SUCCESSOR_PSI_KEY,
    SUCCESSOR_REWARD_PRED_KEY,
)
from metta.rl.diff_horde.cumulants import DiffHordeCumulantsConfig, TDKeyCumulantSpec
from metta.rl.loss.diff_horde import DiffHordeLoss, DiffHordeLossConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext


def _default_substrate_cumulants() -> DiffHordeCumulantsConfig:
    return DiffHordeCumulantsConfig.model_validate(
        [{"kind": "td_key", "name": "substrate_phi", "key": SUCCESSOR_PHI_KEY}]
    )


def _resolve_policy_for_cumulant_inference(policy_assets: PolicyAssetRegistry) -> Any:
    trainable_policy_names = [
        name for name, cfg in policy_assets.configs.items() if cfg.trainable and cfg.optimizer is not None
    ]
    if len(trainable_policy_names) == 1:
        return policy_assets.get(trainable_policy_names[0])
    if len(policy_assets.policies) == 1:
        return next(iter(policy_assets.policies.values()))
    raise RuntimeError(
        "CognitiveSubstrateSuccessorFeaturesLossConfig could not infer cumulant feature width from policy outputs: "
        f"expected exactly one trainable policy, got {trainable_policy_names or sorted(policy_assets.policies)}"
    )


def _prepare_successor_prediction_tensors(
    policy_td: TensorDict,
    sampled_mb: TensorDict,
) -> tuple[Tensor, Tensor, Tensor]:
    pred_next_psi = policy_td["cognitive_substrate_pred_next_psi"].to(dtype=torch.float32)
    psi = policy_td[SUCCESSOR_PSI_KEY].to(dtype=torch.float32)
    if pred_next_psi.shape[:-1] != psi.shape[:-1]:
        raise RuntimeError(
            "Successor prediction loss requires pred_next_psi and psi to share leading dims, got "
            f"{tuple(pred_next_psi.shape)} and {tuple(psi.shape)}"
        )

    if pred_next_psi.dim() == 3:
        batch_time_shape = cast(tuple[int, int], tuple(int(dim) for dim in pred_next_psi.shape[:2]))
        pred_next_psi_btF = pred_next_psi
        psi_btF = psi
    elif pred_next_psi.dim() == 2:
        dones = sampled_mb["dones"]
        if dones.dim() != 2:
            raise RuntimeError(
                "Successor prediction loss expected sampled_mb['dones'] to be rank-2 [B, T] "
                f"when policy outputs are flattened; got {tuple(dones.shape)}"
            )
        batch_time_shape = cast(tuple[int, int], tuple(int(dim) for dim in dones.shape))
        expected = batch_time_shape[0] * batch_time_shape[1]
        if int(pred_next_psi.shape[0]) != expected or int(psi.shape[0]) != expected:
            raise RuntimeError(
                "Successor prediction loss could not reshape flattened policy outputs to [B, T, F]: "
                f"pred_next_psi shape={tuple(pred_next_psi.shape)}, psi shape={tuple(psi.shape)}, "
                f"dones shape={batch_time_shape}"
            )
        pred_next_psi_btF = pred_next_psi.view(batch_time_shape[0], batch_time_shape[1], -1)
        psi_btF = psi.view(batch_time_shape[0], batch_time_shape[1], -1)
    else:
        raise RuntimeError(
            "Successor prediction loss expected pred_next_psi/psi tensors to be rank-2 [B*T, F] or rank-3 [B, T, F], "
            f"got {tuple(pred_next_psi.shape)}"
        )

    dones_bt = sampled_mb["dones"].to(dtype=torch.float32)
    truncateds_bt = sampled_mb["truncateds"].to(dtype=torch.float32)
    if dones_bt.dim() == 1:
        expected = batch_time_shape[0] * batch_time_shape[1]
        if int(dones_bt.shape[0]) != expected or int(truncateds_bt.shape[0]) != expected:
            raise RuntimeError(
                "Successor prediction loss could not reshape done masks to [B, T]: "
                f"dones shape={tuple(dones_bt.shape)}, truncateds shape={tuple(truncateds_bt.shape)}, "
                f"target shape={batch_time_shape}"
            )
        dones_bt = dones_bt.view(batch_time_shape[0], batch_time_shape[1])
        truncateds_bt = truncateds_bt.view(batch_time_shape[0], batch_time_shape[1])
    elif dones_bt.dim() != 2 or truncateds_bt.dim() != 2:
        raise RuntimeError(
            "Successor prediction loss expected done masks to be rank-1 [B*T] or rank-2 [B, T], got "
            f"{tuple(dones_bt.shape)} and {tuple(truncateds_bt.shape)}"
        )

    resets_bt = torch.logical_or(dones_bt > 0.5, truncateds_bt > 0.5)
    return pred_next_psi_btF, psi_btF, resets_bt


def _unused_successor_prediction_anchor(policy_td: TensorDict) -> Tensor:
    if "cognitive_substrate_pred_next_psi" not in policy_td:
        return torch.zeros((), dtype=torch.float32)
    pred_next_psi = policy_td["cognitive_substrate_pred_next_psi"].to(dtype=torch.float32)
    return pred_next_psi.sum() * 0.0


class CognitiveSubstrateSuccessorFeaturesLossConfig(DiffHordeLossConfig):
    loss_coef: float = Field(default=1.0, ge=0)
    td_coef: float = Field(default=1.0, ge=0)
    reward_coef: float = Field(default=1.0, ge=0)
    successor_prediction_coef: float = Field(default=0.0, ge=0)

    intrinsic_enabled: bool = True
    beta_count: float = Field(default=0.01, ge=0)
    epsilon: float = Field(default=1e-4, gt=0)
    beta_delta: float = Field(default=0.001, ge=0)
    delta_clip: float = Field(default=1.0, gt=0)
    beta_successor_prediction: float = Field(default=0.0, ge=0)
    successor_prediction_clip: float = Field(default=1.0, gt=0)

    cumulants: DiffHordeCumulantsConfig = Field(default_factory=_default_substrate_cumulants)
    gamma: float | list[float] = 0.99
    lambda_: float | list[float] = 0.0
    beta: float = 0.0
    normalize_cumulants: bool = False
    cumulant_centering: str = "none"
    aux_module_name: str = "successor_box"
    psi_key: str = SUCCESSOR_PSI_KEY
    h_key: str = SUCCESSOR_H_KEY
    psi_all_actions_key: str | None = None
    h_all_actions_key: str | None = None
    target_log_prob_key: str = "act_log_prob"
    behavior_log_prob_key: str = "act_log_prob"

    @model_validator(mode="after")
    def _align_diff_horde_coefs(self) -> "CognitiveSubstrateSuccessorFeaturesLossConfig":
        self.vf_coef = float(self.td_coef)
        self.aux_coef = float(self.td_coef)
        return self

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: Any,
        device: torch.device,
        instance_name: str,
    ) -> "CognitiveSubstrateSuccessorFeaturesLoss":
        cfg = self.model_copy(deep=True)
        policy = _resolve_policy_for_cumulant_inference(policy_assets)
        unresolved_specs = [
            spec for spec in cfg.cumulants.specs if isinstance(spec, TDKeyCumulantSpec) and spec.size is None
        ]
        if unresolved_specs:
            cfg.cumulants.infer_td_key_sizes_from_policy(policy)
        return CognitiveSubstrateSuccessorFeaturesLoss(policy_assets, trainer_cfg, env, device, instance_name, cfg)


class CognitiveSubstrateSuccessorFeaturesLoss(DiffHordeLoss):
    cfg: CognitiveSubstrateSuccessorFeaturesLossConfig

    __slots__ = ("prev_pred_psi_agentF", "prev_psi_agentF")

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: Any,
        device: torch.device,
        instance_name: str,
        cfg: CognitiveSubstrateSuccessorFeaturesLossConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.prev_psi_agentF = torch.empty((0, self._num_cumulants), dtype=torch.float32, device=self.device)
        self.prev_pred_psi_agentF = torch.empty((0, self._num_cumulants), dtype=torch.float32, device=self.device)
        self.register_state_attr("prev_psi_agentF")
        self.register_state_attr("prev_pred_psi_agentF")

    def get_experience_spec(self) -> Composite:
        spec = super().get_experience_spec()
        scalar_f32 = UnboundedContinuous(shape=torch.Size([]), dtype=torch.float32)
        spec["rewards"] = scalar_f32
        spec["extrinsic_rewards"] = scalar_f32
        spec["intrinsic_rewards"] = scalar_f32
        return spec

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        keys = super().policy_output_keys(policy_td)
        keys.add(SUCCESSOR_REWARD_PRED_KEY)
        keys.add("cognitive_substrate_pred_next_psi")
        return keys

    def on_rollout_start(self, context: ComponentContext | None = None) -> None:
        super().on_rollout_start(context)
        ctx = self._ensure_context(context)
        self._ensure_prev_psi(total_agents=int(ctx.experience.total_agents))
        if float(self.cfg.beta_successor_prediction) > 0:
            self._ensure_prev_pred_psi(total_agents=int(ctx.experience.total_agents))

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        super().run_rollout_postprocess(td, context)
        student_td = td.get(self._primary_policy_name(), None)
        if student_td is None:
            return

        psi_bf = student_td[SUCCESSOR_PSI_KEY].to(device=self.device, dtype=torch.float32).detach()
        agent_ids = student_td["agent_slot_ids"].squeeze(-1).to(device=self.device, dtype=torch.long)
        self._ensure_prev_psi(total_agents=int(context.experience.total_agents))

        prev_psi_bf = self.prev_psi_agentF[agent_ids]
        prev_valid_b = ~torch.isnan(prev_psi_bf).any(dim=-1)
        prev_pred_psi_bf: Tensor | None = None
        prev_pred_psi_valid_b: Tensor | None = None
        if float(self.cfg.beta_successor_prediction) > 0:
            self._ensure_prev_pred_psi(total_agents=int(context.experience.total_agents))
            prev_pred_psi_bf = self.prev_pred_psi_agentF[agent_ids]
            prev_pred_psi_valid_b = ~torch.isnan(prev_pred_psi_bf).any(dim=-1)
        intrinsic_result = compute_successor_intrinsic_bonus(
            psi_bf=psi_bf,
            prev_psi_bf=torch.nan_to_num(prev_psi_bf),
            prev_valid_b=prev_valid_b,
            beta_count=float(self.cfg.beta_count) if self.cfg.intrinsic_enabled else 0.0,
            epsilon=float(self.cfg.epsilon),
            beta_delta=float(self.cfg.beta_delta) if self.cfg.intrinsic_enabled else 0.0,
            delta_clip=float(self.cfg.delta_clip),
            prev_pred_psi_bf=torch.nan_to_num(prev_pred_psi_bf) if prev_pred_psi_bf is not None else None,
            prev_pred_psi_valid_b=prev_pred_psi_valid_b,
            beta_successor_prediction=float(self.cfg.beta_successor_prediction) if self.cfg.intrinsic_enabled else 0.0,
            successor_prediction_clip=float(self.cfg.successor_prediction_clip),
        )

        rewards = student_td["rewards"].to(dtype=torch.float32)
        if "extrinsic_rewards" not in student_td:
            student_td["extrinsic_rewards"] = rewards.detach().clone()
        student_td["intrinsic_rewards"] = intrinsic_result.intrinsic_b.detach().to(
            device=rewards.device, dtype=rewards.dtype
        )
        student_td["rewards"] = rewards + intrinsic_result.intrinsic_b.to(device=rewards.device, dtype=rewards.dtype)

        boundary_b = torch.logical_or(student_td["dones"] > 0.5, student_td["truncateds"] > 0.5).to(device=self.device)
        update_prev_successor_state_(
            prev_psi_agentF=self.prev_psi_agentF,
            agent_ids_b=agent_ids,
            psi_bf=psi_bf,
            boundary_b=boundary_b,
        )
        if float(self.cfg.beta_successor_prediction) > 0:
            update_prev_predicted_successor_state_(
                prev_pred_psi_agentF=self.prev_pred_psi_agentF,
                agent_ids_b=agent_ids,
                pred_next_psi_bf=student_td["cognitive_substrate_pred_next_psi"]
                .to(device=self.device, dtype=torch.float32)
                .detach(),
                boundary_b=boundary_b,
            )
        self.loss_tracker["successor_intrinsic_reward_mean"].append(float(intrinsic_result.intrinsic_b.mean().item()))

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        td_loss, shared_loss_data, skip_backward = super().run_train(shared_loss_data, context, mb_idx)
        if skip_backward:
            return td_loss, shared_loss_data, skip_backward

        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        sampled_mb = cast(TensorDict, shared_loss_data["sampled_mb"])
        extrinsic_rewards = (
            sampled_mb["extrinsic_rewards"] if "extrinsic_rewards" in sampled_mb else sampled_mb["rewards"]
        )
        reward_result = compute_successor_reward_reconstruction_loss(
            reward_pred_bt=policy_td[SUCCESSOR_REWARD_PRED_KEY].to(dtype=torch.float32),
            extrinsic_rewards_bt=extrinsic_rewards.to(dtype=torch.float32),
        )
        successor_prediction_result = self._compute_successor_prediction_loss(
            policy_td=policy_td,
            sampled_mb=sampled_mb,
        )
        successor_prediction_anchor = (
            _unused_successor_prediction_anchor(policy_td).to(device=td_loss.device)
            if float(self.cfg.successor_prediction_coef) <= 0
            else torch.zeros((), dtype=td_loss.dtype, device=td_loss.device)
        )

        total = (
            td_loss
            + float(self.cfg.reward_coef) * reward_result.loss
            + float(self.cfg.successor_prediction_coef) * successor_prediction_result.loss
            + successor_prediction_anchor
        )
        self.loss_tracker["successor_reward_loss"].append(float(reward_result.loss.item()))
        self.loss_tracker["successor_prediction_loss"].append(float(successor_prediction_result.loss.item()))
        self.loss_tracker["successor_total_loss"].append(float(total.item()))
        return float(self.cfg.loss_coef) * total, shared_loss_data, False

    def _ensure_prev_psi(self, *, total_agents: int) -> None:
        expected = (total_agents, self._num_cumulants)
        if self.prev_psi_agentF.shape == expected and self.prev_psi_agentF.device == self.device:
            return
        if self.prev_psi_agentF.numel() == 0:
            self.prev_psi_agentF = torch.full(expected, torch.nan, device=self.device, dtype=torch.float32)
            return
        if self.prev_psi_agentF.shape != expected:
            raise RuntimeError(
                "CognitiveSubstrateSuccessorFeaturesLoss intrinsic-state shape mismatch: "
                f"expected {expected}, got {tuple(self.prev_psi_agentF.shape)}"
            )
        self.prev_psi_agentF = self.prev_psi_agentF.to(device=self.device, dtype=torch.float32)

    def _ensure_prev_pred_psi(self, *, total_agents: int) -> None:
        expected = (total_agents, self._num_cumulants)
        if self.prev_pred_psi_agentF.shape == expected and self.prev_pred_psi_agentF.device == self.device:
            return
        if self.prev_pred_psi_agentF.numel() == 0:
            self.prev_pred_psi_agentF = torch.full(expected, torch.nan, device=self.device, dtype=torch.float32)
            return
        if self.prev_pred_psi_agentF.shape != expected:
            raise RuntimeError(
                "CognitiveSubstrateSuccessorFeaturesLoss successor-prediction-state shape mismatch: "
                f"expected {expected}, got {tuple(self.prev_pred_psi_agentF.shape)}"
            )
        self.prev_pred_psi_agentF = self.prev_pred_psi_agentF.to(device=self.device, dtype=torch.float32)

    def _compute_successor_prediction_loss(
        self, *, policy_td: TensorDict, sampled_mb: TensorDict
    ) -> SuccessorPredictionResult:
        if float(self.cfg.successor_prediction_coef) <= 0:
            return SuccessorPredictionResult(loss=torch.zeros((), dtype=torch.float32, device=self.device))
        pred_next_psi_btF, psi_btF, resets_bt = _prepare_successor_prediction_tensors(policy_td, sampled_mb)
        return compute_successor_prediction_loss(
            pred_next_psi_btF=pred_next_psi_btF,
            psi_btF=psi_btF,
            resets_bt=resets_bt,
        )


__all__ = [
    "CognitiveSubstrateSuccessorFeaturesLoss",
    "CognitiveSubstrateSuccessorFeaturesLossConfig",
]

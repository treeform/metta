from __future__ import annotations

from typing import Any, Optional, cast

import torch
from cortex.cognitive_substrate import (
    COGNITIVE_SUBSTRATE_PREDICTIVE_OUTPUT_KEYS,
    compute_gtd_critic_objective,
    compute_ppo_actor_objective,
    compute_predictive_objective,
    compute_successor_intrinsic_bonus,
    compute_successor_reward_reconstruction_loss,
    predictive_action_head_logits_key,
    resolve_reward_baseline,
    update_prev_successor_state_,
    update_reward_baseline_state_,
)
from pydantic import Field, model_validator
from tensordict import TensorDict
from torch import Tensor
from torchrl.data import Composite, UnboundedContinuous, UnboundedDiscrete

from metta.rl.diff_horde.cumulants import DiffHordeCumulantsConfig, TDKeyCumulantSpec
from metta.rl.loss.diff_horde import DiffHordeLoss, DiffHordeLossConfig
from metta.rl.loss.loss import Loss, LossConfig
from metta.rl.loss.ppo_actor import PPOActor, PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig
from metta.rl.policy_assets import PolicyAssetRegistry
from metta.rl.training import ComponentContext, TrainingEnvironment


class CognitiveSubstrateActorConfig(PPOActorConfig):
    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "CognitiveSubstrateActor":
        return CognitiveSubstrateActor(policy_assets, trainer_cfg, env, device, instance_name, self)


class CognitiveSubstrateActor(PPOActor):
    cfg: CognitiveSubstrateActorConfig

    def _ppo_policy_loss(
        self,
        *,
        advantages: Tensor,
        old_logprob: Tensor,
        new_logprob: Tensor,
        ratio: Optional[Tensor] = None,
    ) -> tuple[Tensor, Tensor, Tensor, Tensor]:
        objective = compute_ppo_actor_objective(
            advantages=advantages,
            old_logprob=old_logprob,
            new_logprob=new_logprob,
            clip_coef=float(self.cfg.clip_coef),
            ratio=ratio,
        )
        return objective.policy_loss, objective.ratio, objective.approx_kl, objective.clipfrac


class CognitiveSubstrateCriticConfig(PPOCriticConfig):
    aux_coef: float = Field(default=1.0, ge=0)
    beta: float = Field(default=1.0, ge=0)
    rho_clip: float = Field(default=1.0, gt=0)
    aux_module_name: str = "gtd_aux"

    def create(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
    ) -> "CognitiveSubstrateCritic":
        return CognitiveSubstrateCritic(policy_assets, trainer_cfg, env, device, instance_name, self)


class CognitiveSubstrateCritic(Loss):
    __slots__ = ("reward_phi_bar_agentF",)

    cfg: CognitiveSubstrateCriticConfig

    def __init__(
        self,
        policy_assets: PolicyAssetRegistry,
        trainer_cfg: Any,
        env: TrainingEnvironment,
        device: torch.device,
        instance_name: str,
        cfg: CognitiveSubstrateCriticConfig,
    ) -> None:
        super().__init__(policy_assets, trainer_cfg, env, device, instance_name, cfg)
        self.reward_phi_bar_agentF = torch.empty((0, 1), dtype=torch.float32, device=self.device)
        self.register_state_attr("reward_phi_bar_agentF")

    def get_experience_spec(self) -> Composite:
        scalar_f32 = UnboundedContinuous(shape=torch.Size([]), dtype=torch.float32)
        return Composite(
            values=scalar_f32,
            rewards=scalar_f32,
            reward_baseline=scalar_f32,
            dones=scalar_f32,
            truncateds=scalar_f32,
        )

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        return {"values", "h_values"}

    def on_rollout_start(self, context: ComponentContext | None = None) -> None:
        ctx = self._ensure_context(context)
        self._ensure_reward_phi_bar_agentF(total_agents=int(ctx.experience.total_agents), context=ctx)

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        student_td = td.get(self._primary_policy_name(), None)
        if student_td is None:
            return

        self._ensure_reward_phi_bar_agentF(total_agents=int(context.experience.total_agents), context=context)
        agent_ids = student_td["agent_slot_ids"].squeeze(-1).to(dtype=torch.long)
        rewards_b1 = (
            student_td["rewards"].to(device=self.reward_phi_bar_agentF.device, dtype=torch.float32).reshape(-1, 1)
        )

        avg_reward = context.state.avg_reward
        avg_reward_agent = (
            avg_reward.to(device=self.reward_phi_bar_agentF.device, dtype=torch.float32)
            if isinstance(avg_reward, Tensor) and avg_reward.numel() == int(context.experience.total_agents)
            else None
        )
        baseline_b1 = resolve_reward_baseline(
            reward_phi_bar_agentF=self.reward_phi_bar_agentF,
            agent_ids_b=agent_ids,
            rewards_b1=rewards_b1,
            avg_reward_agent=avg_reward_agent,
        )
        student_td["reward_baseline"] = baseline_b1.squeeze(-1).detach()

        update_reward_baseline_state_(
            reward_phi_bar_agentF=self.reward_phi_bar_agentF,
            agent_ids_b=agent_ids,
            rewards_b1=rewards_b1,
            baseline_b1=baseline_b1,
            eta=float(context.current_slice_cfg.advantage.reward_centering.beta),
        )

    def run_train(
        self, shared_loss_data: TensorDict, context: ComponentContext, mb_idx: int
    ) -> tuple[Tensor, TensorDict, bool]:
        del mb_idx
        assert self.loss_tracker is not None
        assert self.replay is not None
        minibatch = cast(TensorDict, shared_loss_data["sampled_mb"])
        if minibatch.batch_size.numel() == 0:
            return self._zero(), shared_loss_data, False

        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        old_values = minibatch["values"]
        new_values = policy_td["values"].reshape(old_values.shape)
        if "h_values" not in policy_td:
            raise RuntimeError("CognitiveSubstrateCritic requires policy output key 'h_values'")
        h_values = policy_td["h_values"]
        if h_values.dim() == 3 and h_values.shape[-1] == 1:
            h_values = h_values.squeeze(-1)
        h_values = h_values.reshape(old_values.shape)

        rho_bt = shared_loss_data.get("importance_sampling_ratio", None)
        if rho_bt is None:
            raise RuntimeError("CognitiveSubstrateCritic requires shared_loss_data['importance_sampling_ratio']")
        rho_bt = rho_bt.reshape(old_values.shape).detach()

        teacher_mask_b = minibatch["teacher_mask"][:, 0].to(dtype=torch.bool) if "teacher_mask" in minibatch else None
        aux_module = getattr(self.policy, self.cfg.aux_module_name, None)
        components = getattr(self.policy, "components", None)
        if aux_module is None and components is not None:
            aux_module = components.get(self.cfg.aux_module_name, None)
        aux_params = tuple(aux_module.parameters()) if aux_module is not None else ()

        advantage_cfg = context.current_slice_cfg.advantage
        result = compute_gtd_critic_objective(
            new_values_bt=new_values.to(dtype=torch.float32),
            h_values_bt=h_values.to(dtype=torch.float32),
            rewards_bt=minibatch["rewards"].reshape(old_values.shape).to(dtype=torch.float32),
            reward_baseline_bt=minibatch["reward_baseline"].reshape(old_values.shape).to(dtype=torch.float32),
            resets_bt=torch.logical_or(
                minibatch["dones"].reshape(old_values.shape) > 0.5,
                minibatch["truncateds"].reshape(old_values.shape) > 0.5,
            ).to(dtype=torch.float32),
            rho_bt=rho_bt.to(dtype=torch.float32),
            gamma=float(advantage_cfg.gamma),
            gae_lambda=float(advantage_cfg.gae_lambda),
            rho_clip=float(self.cfg.rho_clip),
            vf_coef=float(self.cfg.vf_coef),
            aux_coef=float(self.cfg.aux_coef),
            beta=float(self.cfg.beta),
            aux_params=aux_params,
            teacher_mask_b=teacher_mask_b,
        )
        shared_loss_data["advantages_pg"] = result.delta_lambda
        minibatch["returns"] = result.returns

        self.loss_tracker["value_loss"].append(float(result.total.item()))
        self.loss_tracker["gtd_critic_loss"].append(float(result.critic_loss.item()))
        self.loss_tracker["gtd_aux_loss"].append(float(result.aux_loss.item()))
        self.loss_tracker["gtd_h_mse"].append(float(result.h_mse.item()))
        self.loss_tracker["gtd_delta_lambda_abs"].append(float(result.delta_lambda[:, :-1].abs().mean().item()))
        if result.rho_clipfrac is not None:
            self.loss_tracker["teacher_td_lambda_rho_clipfrac"].append(float(result.rho_clipfrac.item()))

        update_td = TensorDict(
            {"values": new_values.reshape(old_values.shape).detach()},
            batch_size=minibatch.batch_size,
        )
        indices = shared_loss_data["indices"]
        self.replay.update(indices[:, 0], update_td)
        return result.total, shared_loss_data, False

    def on_train_phase_end(self, context: ComponentContext | None = None) -> None:
        assert self.replay is not None
        assert self.loss_tracker is not None
        with torch.no_grad():
            values: Tensor = self.replay.buffer["values"]
            adv_full: Tensor = self.replay.buffer["advantages_full"]
            y_pred = values.flatten()
            y_true = adv_full.flatten() + values.flatten()
            var_y = y_true.var()
            ev = (1 - (y_true - y_pred).var() / var_y).item() if var_y > 0 else 0.0
            self.loss_tracker["explained_variance"].append(float(ev))
        super().on_train_phase_end(context)

    def _ensure_reward_phi_bar_agentF(self, *, total_agents: int, context: ComponentContext) -> None:
        expected = (total_agents, 1)
        if self.reward_phi_bar_agentF.shape == expected and self.reward_phi_bar_agentF.device == self.device:
            return
        if self.reward_phi_bar_agentF.numel() == 0:
            avg_reward = context.state.avg_reward
            if isinstance(avg_reward, Tensor) and avg_reward.numel() == total_agents:
                self.reward_phi_bar_agentF = (
                    avg_reward.to(device=self.device, dtype=torch.float32).reshape(-1, 1).clone()
                )
            else:
                self.reward_phi_bar_agentF = torch.full(expected, torch.nan, device=self.device, dtype=torch.float32)
            return
        if self.reward_phi_bar_agentF.shape != expected:
            raise RuntimeError(
                "CognitiveSubstrateCritic reward baseline shape mismatch: "
                f"expected {expected}, got {tuple(self.reward_phi_bar_agentF.shape)}"
            )
        self.reward_phi_bar_agentF = self.reward_phi_bar_agentF.to(device=self.device, dtype=torch.float32)


class CognitiveSubstratePredictiveLossConfig(LossConfig):
    loss_coef: float = Field(default=1.0, ge=0)
    latent_coef: float = Field(default=1.0, ge=0)
    reward_coef: float = Field(default=1.0, ge=0)
    value_coef: float = Field(default=1.0, ge=0)
    action_head_policy_coefs: list[float] = Field(default_factory=lambda: [1.0, 1.0])

    def create(
        self,
        policy_assets: Any,
        trainer_cfg: Any,
        env: Any,
        device: torch.device,
        instance_name: str,
    ) -> "CognitiveSubstratePredictiveLoss":
        return CognitiveSubstratePredictiveLoss(policy_assets, trainer_cfg, env, device, instance_name, self)


class CognitiveSubstratePredictiveLoss(Loss):
    cfg: CognitiveSubstratePredictiveLossConfig

    def get_experience_spec(self) -> Composite:
        spec = Composite(
            actions=UnboundedDiscrete(shape=torch.Size([]), dtype=torch.int32),
        )
        if self.env.policy_env_info.vibe_action_names:
            spec["vibe_actions"] = UnboundedDiscrete(shape=torch.Size([]), dtype=torch.int32)
        return spec

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        keys = set(COGNITIVE_SUBSTRATE_PREDICTIVE_OUTPUT_KEYS)
        keys.update({"full_log_probs", "values"})
        keys.add(predictive_action_head_logits_key(0))
        if policy_td is not None and "vibe_full_log_probs" in policy_td:
            keys.add("vibe_full_log_probs")
        if policy_td is not None and predictive_action_head_logits_key(1) in policy_td:
            keys.add(predictive_action_head_logits_key(1))
        return keys

    def run_train(
        self,
        shared_loss_data: TensorDict,
        context: ComponentContext,
        mb_idx: int,
    ) -> tuple[Tensor, TensorDict, bool]:
        del context, mb_idx
        policy_td = cast(TensorDict, shared_loss_data["policy_td"])
        sampled_mb = cast(TensorDict, shared_loss_data["sampled_mb"])
        if "advantages" not in shared_loss_data:
            raise RuntimeError(
                "CognitiveSubstratePredictiveLoss requires advantages; ensure ppo_critic runs before it."
            )
        advantages = shared_loss_data["advantages"].to(dtype=torch.float32)

        extrinsic_rewards = (
            sampled_mb["extrinsic_rewards"] if "extrinsic_rewards" in sampled_mb else sampled_mb["rewards"]
        )
        pred_action_head_logits: list[Tensor] = [
            policy_td[predictive_action_head_logits_key(0)].to(dtype=torch.float32)
        ]
        target_action_head_log_probs: list[Tensor] = [policy_td["full_log_probs"].to(dtype=torch.float32).detach()]
        if predictive_action_head_logits_key(1) in policy_td and "vibe_full_log_probs" in policy_td:
            pred_action_head_logits.append(policy_td[predictive_action_head_logits_key(1)].to(dtype=torch.float32))
            target_action_head_log_probs.append(policy_td["vibe_full_log_probs"].to(dtype=torch.float32).detach())

        result = compute_predictive_objective(
            z_btF=policy_td["cognitive_substrate_z"].to(dtype=torch.float32),
            pred_latents_btHF=policy_td["cognitive_substrate_pred_latents"].to(dtype=torch.float32),
            pred_rewards_btH=policy_td["cognitive_substrate_pred_rewards"].to(dtype=torch.float32),
            pred_values_btH=policy_td["cognitive_substrate_pred_values"].to(dtype=torch.float32),
            pred_action_head_logits_btHA=pred_action_head_logits,
            target_action_head_log_probs_btA=target_action_head_log_probs,
            extrinsic_rewards_bt=extrinsic_rewards.to(dtype=torch.float32),
            value_targets_bt=(sampled_mb["values"].to(dtype=torch.float32) + advantages).detach(),
            boundary_bt=torch.logical_or(sampled_mb["dones"] > 0.5, sampled_mb["truncateds"] > 0.5),
            latent_coef=float(self.cfg.latent_coef),
            reward_coef=float(self.cfg.reward_coef),
            value_coef=float(self.cfg.value_coef),
            action_head_policy_coefs=self.cfg.action_head_policy_coefs,
        )
        if result.active_horizons == 0:
            return self._zero(), shared_loss_data, False

        self.loss_tracker["predictive_total_loss"].append(float(result.total.item()))
        self.loss_tracker["predictive_latent_loss"].append(float(result.latent_loss.item()))
        self.loss_tracker["predictive_reward_loss"].append(float(result.reward_loss.item()))
        self.loss_tracker["predictive_value_loss"].append(float(result.value_loss.item()))
        for head_index, policy_loss in enumerate(result.action_head_policy_losses):
            if bool(policy_loss.abs().item() > 0):
                self.loss_tracker[f"predictive_action_head_policy_loss_{head_index}"].append(float(policy_loss.item()))

        return float(self.cfg.loss_coef) * result.total, shared_loss_data, False


def _default_substrate_cumulants() -> DiffHordeCumulantsConfig:
    return DiffHordeCumulantsConfig.model_validate(
        [{"kind": "td_key", "name": "substrate_phi", "key": "cognitive_substrate_phi"}]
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


class CognitiveSubstrateSuccessorFeaturesLossConfig(DiffHordeLossConfig):
    loss_coef: float = Field(default=1.0, ge=0)
    td_coef: float = Field(default=1.0, ge=0)
    reward_coef: float = Field(default=1.0, ge=0)

    intrinsic_enabled: bool = True
    beta_count: float = Field(default=0.01, ge=0)
    epsilon: float = Field(default=1e-4, gt=0)
    beta_delta: float = Field(default=0.001, ge=0)
    delta_clip: float = Field(default=1.0, gt=0)

    cumulants: DiffHordeCumulantsConfig = Field(default_factory=_default_substrate_cumulants)
    gamma: float | list[float] = 0.99
    lambda_: float | list[float] = 0.0
    beta: float = 0.0
    normalize_cumulants: bool = False
    cumulant_centering: str = "none"
    aux_module_name: str = "successor_box"
    psi_key: str = "cognitive_substrate_psi"
    h_key: str = "cognitive_substrate_h"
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

    __slots__ = ("prev_psi_agentF",)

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
        self.register_state_attr("prev_psi_agentF")

    def get_experience_spec(self) -> Composite:
        spec = super().get_experience_spec()
        scalar_f32 = UnboundedContinuous(shape=torch.Size([]), dtype=torch.float32)
        spec["rewards"] = scalar_f32
        spec["extrinsic_rewards"] = scalar_f32
        spec["intrinsic_rewards"] = scalar_f32
        return spec

    def policy_output_keys(self, policy_td: Optional[TensorDict] = None) -> set[str]:
        keys = super().policy_output_keys(policy_td)
        keys.add("cognitive_substrate_sf_reward_pred")
        return keys

    def on_rollout_start(self, context: ComponentContext | None = None) -> None:
        super().on_rollout_start(context)
        ctx = self._ensure_context(context)
        self._ensure_prev_psi(total_agents=int(ctx.experience.total_agents))

    def run_rollout_postprocess(self, td: TensorDict, context: ComponentContext) -> None:
        super().run_rollout_postprocess(td, context)
        student_td = td.get(self._primary_policy_name(), None)
        if student_td is None:
            return

        psi_bf = student_td["cognitive_substrate_psi"].to(device=self.device, dtype=torch.float32).detach()
        agent_ids = student_td["agent_slot_ids"].squeeze(-1).to(device=self.device, dtype=torch.long)
        self._ensure_prev_psi(total_agents=int(context.experience.total_agents))

        prev_psi_bf = self.prev_psi_agentF[agent_ids]
        prev_valid_b = ~torch.isnan(prev_psi_bf).any(dim=-1)
        intrinsic_result = compute_successor_intrinsic_bonus(
            psi_bf=psi_bf,
            prev_psi_bf=torch.nan_to_num(prev_psi_bf),
            prev_valid_b=prev_valid_b,
            beta_count=float(self.cfg.beta_count) if self.cfg.intrinsic_enabled else 0.0,
            epsilon=float(self.cfg.epsilon),
            beta_delta=float(self.cfg.beta_delta) if self.cfg.intrinsic_enabled else 0.0,
            delta_clip=float(self.cfg.delta_clip),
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
            reward_pred_bt=policy_td["cognitive_substrate_sf_reward_pred"].to(dtype=torch.float32),
            extrinsic_rewards_bt=extrinsic_rewards.to(dtype=torch.float32),
        )

        total = td_loss + float(self.cfg.reward_coef) * reward_result.loss
        self.loss_tracker["successor_reward_loss"].append(float(reward_result.loss.item()))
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


__all__ = [
    "CognitiveSubstrateActor",
    "CognitiveSubstrateActorConfig",
    "CognitiveSubstrateCritic",
    "CognitiveSubstrateCriticConfig",
    "CognitiveSubstratePredictiveLoss",
    "CognitiveSubstratePredictiveLossConfig",
    "CognitiveSubstrateSuccessorFeaturesLoss",
    "CognitiveSubstrateSuccessorFeaturesLossConfig",
]

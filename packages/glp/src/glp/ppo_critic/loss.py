from __future__ import annotations

import logging
from typing import Literal, Protocol, cast, runtime_checkable

import torch
import torch.nn as nn
from pydantic import Field
from tensordict import TensorDict
from torch import Tensor

from glp.core.loss import Loss, LossConfig, LossStepResult, LossTrainInput, ReplayFieldSpec
from glp.core.protocols import TrainingContext
from glp.ppo.advantage import compute_advantage, compute_delta_lambda
from glp.ppo.diff_horde import diff_horde_delta_lambda, diff_horde_update_phi_bar_agents_

__all__ = ["PPOCriticLoss", "PPOCriticLossConfig", "PPOCriticRuntime"]

logger = logging.getLogger(__name__)


class PPOCriticLossConfig(LossConfig):
    vf_clip_coef: float = Field(ge=0)
    vf_coef: float = Field(ge=0)
    critic_update: Literal["mse", "gtd_lambda"]
    aux_coef: float = Field(ge=0)
    beta: float = Field(ge=0)
    rho_clip: float = Field(gt=0)
    gamma: float = Field(ge=0, le=1.0)
    gae_lambda: float = Field(ge=0, le=1.0)
    vtrace_rho_clip: float = Field(gt=0)
    vtrace_c_clip: float = Field(gt=0)
    reward_centering_beta: float = Field(gt=0, le=1.0)
    clip_vloss: bool = True
    reward_centering_enabled: bool = True
    values_key: str = "values"
    h_values_key: str = "h_values"
    rewards_key: str = "rewards"
    reward_baseline_key: str = "reward_baseline"
    dones_key: str = "dones"
    truncateds_key: str = "truncateds"
    advantages_key: str = "advantages"
    advantages_pg_key: str = "advantages_pg"
    returns_key: str = "returns"
    importance_sampling_ratio_key: str = "importance_sampling_ratio"
    teacher_mask_key: str = "teacher_mask"
    agent_slot_ids_key: str = "agent_slot_ids"


@runtime_checkable
class PPOCriticRuntime(TrainingContext, Protocol):
    total_agents: int
    avg_reward: Tensor


def _require_runtime(context: TrainingContext) -> PPOCriticRuntime:
    if not isinstance(context, PPOCriticRuntime):
        raise RuntimeError("PPOCriticLoss requires a runtime context with total_agents and avg_reward")
    return context


class PPOCriticLoss(Loss):
    """Portable PPO critic loss.

    Rollout expects the student-policy TensorDict with `agent_slot_ids` and `rewards`.
    Training expects:
    - `step.train_td[cfg.values_key]` and `step.train_td[cfg.h_values_key]` for `critic_update="gtd_lambda"`
    - `step.minibatch_td[cfg.values_key]`, `[cfg.rewards_key]`, `[cfg.reward_baseline_key]`,
      `[cfg.dones_key]`, `[cfg.truncateds_key]`
    - `step.shared_td[cfg.advantages_key]` plus optional `[cfg.advantages_pg_key]` and
      `[cfg.importance_sampling_ratio_key]`
    """

    __slots__ = ("reward_phi_bar_agentF",)

    cfg: PPOCriticLossConfig

    def __init__(
        self,
        *,
        device: torch.device,
        cfg: PPOCriticLossConfig,
        policy: nn.Module | None = None,
    ) -> None:
        super().__init__(device=device, cfg=cfg, policy=policy)
        self.reward_phi_bar_agentF = torch.empty((0, 1), dtype=torch.float32, device=self.device)
        self.register_state_attr("reward_phi_bar_agentF")

    def replay_field_specs(self) -> tuple[ReplayFieldSpec, ...]:
        return (
            ReplayFieldSpec(key="actions", kind="discrete", dtype=torch.int32),
            ReplayFieldSpec(key=self.cfg.values_key, kind="continuous", dtype=torch.float32),
            ReplayFieldSpec(key=self.cfg.rewards_key, kind="continuous", dtype=torch.float32),
            ReplayFieldSpec(key=self.cfg.dones_key, kind="continuous", dtype=torch.float32),
            ReplayFieldSpec(key=self.cfg.truncateds_key, kind="continuous", dtype=torch.float32),
        )

    def required_policy_output_keys(self) -> set[str]:
        if self.cfg.critic_update == "gtd_lambda":
            return {self.cfg.values_key, self.cfg.h_values_key}
        return {self.cfg.values_key}

    def on_rollout_start(self, context: TrainingContext | None = None) -> None:
        if context is None:
            raise RuntimeError("PPOCriticLoss.on_rollout_start requires runtime context")
        self._ensure_reward_phi_bar_agentF(runtime=_require_runtime(context))

    def run_rollout_postprocess(self, td: TensorDict, context: TrainingContext) -> None:
        runtime = _require_runtime(context)
        self._ensure_reward_phi_bar_agentF(runtime=runtime)

        agent_ids = td[self.cfg.agent_slot_ids_key].squeeze(-1).to(dtype=torch.long)
        rewards = (
            td[self.cfg.rewards_key]
            .to(
                device=self.reward_phi_bar_agentF.device,
                dtype=torch.float32,
            )
            .reshape(-1, 1)
        )

        if self.cfg.reward_centering_enabled:
            baseline_b1 = self.reward_phi_bar_agentF[agent_ids]
            uninitialized = torch.isnan(baseline_b1)
            if bool(uninitialized.any()):
                baseline_b1 = torch.where(uninitialized, rewards, baseline_b1)
            with torch.no_grad():
                self.reward_phi_bar_agentF[agent_ids] = baseline_b1
            td[self.cfg.reward_baseline_key] = baseline_b1.squeeze(-1).detach()

            with torch.no_grad():
                diff_horde_update_phi_bar_agents_(
                    phi_bar_agentF=self.reward_phi_bar_agentF,
                    agent_ids_b=agent_ids,
                    phi_bF=rewards,
                    eta=float(self.cfg.reward_centering_beta),
                )
                updated_baseline_b = self.reward_phi_bar_agentF[agent_ids].squeeze(-1)
        else:
            updated_baseline_b = torch.zeros_like(rewards.squeeze(-1))
            td[self.cfg.reward_baseline_key] = updated_baseline_b.detach()

        self._sync_avg_reward_state(runtime=runtime, agent_ids=agent_ids, baseline_b=updated_baseline_b)

    def run_train(self, step: LossTrainInput, context: TrainingContext) -> LossStepResult:
        _ = _require_runtime(context)
        minibatch = step.minibatch_td
        if minibatch.batch_size.numel() == 0:
            return LossStepResult(loss=self._zero(), shared_td=step.shared_td)

        self._ensure_advantages_pg(step)

        old_values: Tensor = minibatch[self.cfg.values_key]
        if self.cfg.critic_update == "gtd_lambda":
            if self.replay is None:
                raise RuntimeError("PPOCriticLoss requires an attached replay buffer")
            if step.indices is None:
                raise RuntimeError("PPOCriticLoss requires LossTrainInput.indices to update replay values")
            if self.cfg.h_values_key not in step.train_td:
                raise RuntimeError(f"Policy must output '{self.cfg.h_values_key}' for critic_update='gtd_lambda'")

            new_values = step.train_td[self.cfg.values_key].reshape(old_values.shape)
            h_values = step.train_td[self.cfg.h_values_key]
            if h_values.dim() == 3 and h_values.shape[-1] == 1:
                h_values = h_values.squeeze(-1)
            h_values = h_values.reshape(old_values.shape)

            rewards_bt = minibatch[self.cfg.rewards_key].reshape(old_values.shape)
            reward_baseline_bt = minibatch[self.cfg.reward_baseline_key].reshape(old_values.shape)
            dones_bt = minibatch[self.cfg.dones_key].reshape(old_values.shape)
            truncateds_bt = minibatch[self.cfg.truncateds_key].reshape(old_values.shape)
            resets_bt = torch.logical_or(dones_bt > 0.5, truncateds_bt > 0.5).to(dtype=new_values.dtype)

            rho_bt = step.shared_td.get(self.cfg.importance_sampling_ratio_key, None)
            if rho_bt is None:
                raise RuntimeError(
                    f"TD(λ) off-policy correction requires shared_td['{self.cfg.importance_sampling_ratio_key}']"
                )
            rho_bt = rho_bt.reshape(old_values.shape).detach()

            metrics: dict[str, float] = {}
            rho_clip = float(self.cfg.rho_clip)
            if self.cfg.teacher_mask_key in minibatch:
                teacher_mask = minibatch[self.cfg.teacher_mask_key][:, 0].to(dtype=torch.bool)
                if bool(teacher_mask.any()):
                    rho_trim = rho_bt[teacher_mask][:, :-1]
                    metrics["teacher_td_lambda_rho_clipfrac"] = float((rho_trim > rho_clip).float().mean().item())

            delta_lambda_bt1F, _ = diff_horde_delta_lambda(
                psi_btF=new_values.unsqueeze(-1),
                phi_btF=rewards_bt.unsqueeze(-1),
                phi_bar_btF=reward_baseline_bt.unsqueeze(-1),
                resets_bt=resets_bt,
                gamma=float(self.cfg.gamma),
                lambda_=float(self.cfg.gae_lambda),
                rho_bt=rho_bt,
                rho_clip=rho_clip,
            )

            delta_lambda = torch.zeros_like(new_values)
            delta_lambda[:, :-1] = delta_lambda_bt1F.squeeze(-1)
            step.shared_td[self.cfg.advantages_pg_key] = delta_lambda
            minibatch[self.cfg.returns_key] = (new_values + delta_lambda).detach()

            dl = delta_lambda[:, :-1]
            v_t = new_values[:, :-1]
            h_t = h_values[:, :-1]

            critic_loss = (h_t.detach() * dl).mean() - ((dl.detach() - h_t.detach()) * v_t).mean()

            l2_sum = torch.tensor(0.0, device=critic_loss.device, dtype=critic_loss.dtype)
            l2_count = 0
            if self.cfg.beta > 0:
                for param in self._aux_module_parameters():
                    l2_sum = l2_sum + (param * param).sum()
                    l2_count += int(param.numel())
            l2 = l2_sum / max(l2_count, 1)
            aux_loss = 0.5 * ((dl.detach() - h_t) ** 2).mean() + 0.5 * float(self.cfg.beta) * l2

            total = float(self.cfg.vf_coef) * critic_loss + float(self.cfg.aux_coef) * aux_loss
            metrics["value_loss"] = float(total.item())
            metrics["gtd_critic_loss"] = float(critic_loss.item())
            metrics["gtd_aux_loss"] = float(aux_loss.item())
            metrics["gtd_h_mse"] = float(((dl.detach() - h_t) ** 2).mean().item())
            metrics["gtd_delta_lambda_abs"] = float(dl.detach().abs().mean().item())

            update_td = TensorDict(
                {
                    self.cfg.values_key: new_values.reshape(minibatch[self.cfg.values_key].shape).detach(),
                },
                batch_size=minibatch.batch_size,
            )
            self.replay.update(step.indices[:, 0], update_td)

            return LossStepResult(loss=total, shared_td=step.shared_td, metrics=metrics)

        advantages_mb = cast(
            Tensor,
            step.shared_td.get(self.cfg.advantages_pg_key, step.shared_td[self.cfg.advantages_key]),
        )
        returns = advantages_mb + minibatch[self.cfg.values_key]
        minibatch[self.cfg.returns_key] = returns

        newvalue_reshaped: Tensor | None = None
        newvalue: Tensor | None = None
        if self.cfg.values_key in step.train_td:
            newvalue = cast(Tensor, step.train_td[self.cfg.values_key])
            newvalue_reshaped = newvalue.view(returns.shape)

        if newvalue_reshaped is not None:
            if self.cfg.clip_vloss:
                v_loss_unclipped = (newvalue_reshaped - returns) ** 2
                vf_clip_coef = float(self.cfg.vf_clip_coef)
                v_clipped = old_values + torch.clamp(newvalue_reshaped - old_values, -vf_clip_coef, vf_clip_coef)
                v_loss_clipped = (v_clipped - returns) ** 2
                v_loss_vec = 0.5 * torch.max(v_loss_unclipped, v_loss_clipped)
            else:
                v_loss_vec = 0.5 * ((newvalue_reshaped - returns) ** 2)

            v_loss = v_loss_vec.mean()
            step.shared_td["ppo_val_loss_vec"] = v_loss_vec

            if self.replay is None:
                raise RuntimeError("PPOCriticLoss requires an attached replay buffer")
            if step.indices is None:
                raise RuntimeError("PPOCriticLoss requires LossTrainInput.indices to update replay values")

            update_td = TensorDict(
                {
                    self.cfg.values_key: newvalue.view(minibatch[self.cfg.values_key].shape).detach(),
                },
                batch_size=minibatch.batch_size,
            )
            self.replay.update(step.indices[:, 0], update_td)
        else:
            v_loss = 0.5 * ((old_values - returns) ** 2).mean()

        v_loss = v_loss * float(self.cfg.vf_coef)
        return LossStepResult(
            loss=v_loss,
            shared_td=step.shared_td,
            metrics={"value_loss": float(v_loss.item())},
        )

    def _sync_avg_reward_state(self, *, runtime: PPOCriticRuntime, agent_ids: Tensor, baseline_b: Tensor) -> None:
        total_agents = int(runtime.total_agents)
        avg_reward = runtime.avg_reward
        if isinstance(avg_reward, Tensor) and avg_reward.numel() == total_agents:
            avg_reward = avg_reward.to(device=self.device, dtype=torch.float32)
        else:
            avg_reward = torch.full((total_agents,), torch.nan, device=self.device, dtype=torch.float32)
        avg_reward[agent_ids] = baseline_b
        runtime.avg_reward = avg_reward

    def _ensure_reward_phi_bar_agentF(self, *, runtime: PPOCriticRuntime) -> None:
        total_agents = int(runtime.total_agents)
        expected = (total_agents, 1)
        if self.reward_phi_bar_agentF.shape == expected and self.reward_phi_bar_agentF.device == self.device:
            return

        avg_reward = runtime.avg_reward
        if isinstance(avg_reward, Tensor) and avg_reward.numel() == total_agents:
            baseline = avg_reward.to(device=self.device, dtype=torch.float32).reshape(-1, 1).clone()
        else:
            baseline = torch.full(expected, torch.nan, device=self.device, dtype=torch.float32)

        if self.reward_phi_bar_agentF.numel() not in (0, total_agents):
            logger.warning(
                "PPOCriticLoss reward baseline shape mismatch during restore: expected %s, got %s. "
                "Reinitializing from current runtime state.",
                expected,
                tuple(self.reward_phi_bar_agentF.shape),
            )
        self.reward_phi_bar_agentF = baseline

    def _ensure_advantages_pg(self, step: LossTrainInput) -> None:
        if self.cfg.advantages_pg_key in step.shared_td:
            return

        minibatch = step.minibatch_td
        if self.cfg.critic_update == "gtd_lambda":
            if self.cfg.values_key not in minibatch:
                raise RuntimeError(f"delta_lambda advantages require minibatch['{self.cfg.values_key}']")

            new_values = step.train_td[self.cfg.values_key]
            if new_values.dim() == 3 and new_values.shape[-1] == 1:
                new_values = new_values.squeeze(-1)
            new_values = new_values.reshape(minibatch[self.cfg.values_key].shape)

            centered_rewards = minibatch[self.cfg.rewards_key] - minibatch[self.cfg.reward_baseline_key]
            episode_boundaries = torch.logical_or(
                minibatch[self.cfg.dones_key] > 0.5, minibatch[self.cfg.truncateds_key] > 0.5
            ).to(dtype=minibatch[self.cfg.dones_key].dtype)
            step.shared_td[self.cfg.advantages_pg_key] = compute_delta_lambda(
                values=new_values,
                rewards=centered_rewards,
                dones=episode_boundaries,
                gamma=float(self.cfg.gamma),
                gae_lambda=float(self.cfg.gae_lambda),
            )
            return

        values_for_adv = minibatch[self.cfg.values_key] if self.cfg.values_key in minibatch else None
        if values_for_adv is not None:
            if values_for_adv.dim() > 2:
                values_for_adv = values_for_adv.mean(dim=-1)

            importance_sampling_ratio = step.shared_td.get(self.cfg.importance_sampling_ratio_key, None)
            if importance_sampling_ratio is None:
                importance_sampling_ratio = torch.ones_like(values_for_adv)

            with torch.no_grad():
                centered_rewards = minibatch[self.cfg.rewards_key] - minibatch[self.cfg.reward_baseline_key]
                episode_boundaries = torch.logical_or(
                    minibatch[self.cfg.dones_key] > 0.5, minibatch[self.cfg.truncateds_key] > 0.5
                ).to(dtype=minibatch[self.cfg.dones_key].dtype)
                step.shared_td[self.cfg.advantages_pg_key] = compute_advantage(
                    values_for_adv,
                    centered_rewards,
                    episode_boundaries,
                    importance_sampling_ratio,
                    step.shared_td[self.cfg.advantages_key].clone(),
                    float(self.cfg.gamma),
                    float(self.cfg.gae_lambda),
                    self.device,
                    float(self.cfg.vtrace_rho_clip),
                    float(self.cfg.vtrace_c_clip),
                )
                minibatch[self.cfg.returns_key] = (values_for_adv + step.shared_td[self.cfg.advantages_pg_key]).detach()
            return

        step.shared_td[self.cfg.advantages_pg_key] = step.shared_td[self.cfg.advantages_key]

    def _aux_module_parameters(self) -> tuple[Tensor, ...]:
        aux_module = getattr(self.policy, "gtd_aux", None)
        components = getattr(self.policy, "components", None)
        if aux_module is None and components is not None:
            aux_module = components.get("gtd_aux", None)
        if aux_module is None:
            return ()
        return tuple(aux_module.parameters())

    def _zero(self) -> Tensor:
        return torch.tensor(0.0, device=self.device, dtype=torch.float32)

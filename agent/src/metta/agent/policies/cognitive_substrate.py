from __future__ import annotations

from collections.abc import Callable
from typing import List, Optional

import torch
from cortex.cells import AGaLiTeCellConfig, AxonCellConfig, CellConfig, sLSTMCellConfig
from cortex.cognitive_substrate import (
    DefaultDecisionBox,
    DefaultPredictiveBox,
    DefaultSuccessorBox,
    PredictiveRolloutOutputs,
    SuccessorOutputs,
)
from cortex.config import MultiScaleStackConfig
from cortex.rl.feature_extractors import (
    FeatureExtractorConfig,
    TokenPerceiverFeatureExtractorConfig,
    feature_extractor_input_kind,
    feature_extractor_output_dim,
    token_feature_extractor_ignore_inventory_power_tokens,
    token_feature_extractor_max_tokens,
)
from cortex.stacks import build_multiscale_stack_config
from pydantic import ConfigDict, Field, model_validator
from tensordict import TensorDict
from torch import Tensor

from metta.agent.components.actor import ActionProbsConfig
from metta.agent.components.cognitive_substrate import (
    PRED_STATE_KEY,
    RL_STATE_KEY,
    SF_STATE_KEY,
    CognitiveSubstrateTDConfig,
)
from metta.agent.components.component_config import ComponentConfig
from metta.agent.components.feature_extractor import FeatureExtractorComponentConfig
from metta.agent.components.obs_shim import ObsShimBoxConfig, ObsShimTokensConfig
from metta.agent.policy import Policy, PolicyArchitecture
from metta.agent.policy_auto_builder import PolicyAutoBuilder
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

LATENT_KEY = "cognitive_substrate_z"
PREDICTIVE_LATENTS_KEY = "cognitive_substrate_pred_latents"
PREDICTIVE_REWARDS_KEY = "cognitive_substrate_pred_rewards"
PREDICTIVE_VALUES_KEY = "cognitive_substrate_pred_values"

SUCCESSOR_PHI_KEY = "cognitive_substrate_phi"
SUCCESSOR_PSI_KEY = "cognitive_substrate_psi"
SUCCESSOR_H_KEY = "cognitive_substrate_h"
SUCCESSOR_REWARD_PRED_KEY = "cognitive_substrate_sf_reward_pred"

PREDICTIVE_OUTPUT_KEYS = {
    LATENT_KEY,
    PREDICTIVE_LATENTS_KEY,
    PREDICTIVE_REWARDS_KEY,
    PREDICTIVE_VALUES_KEY,
}


def predictive_action_head_logits_key(index: int) -> str:
    return f"cognitive_substrate_pred_action_head_logits_{index}"


def set_successor_policy_outputs(td: TensorDict, outputs: SuccessorOutputs) -> None:
    td.set(SUCCESSOR_PHI_KEY, outputs.phi)
    td.set(SUCCESSOR_PSI_KEY, outputs.psi)
    td.set(SUCCESSOR_H_KEY, outputs.h)
    td.set(SUCCESSOR_REWARD_PRED_KEY, outputs.reward_pred)


def set_predictive_rollout_policy_outputs(
    td: TensorDict,
    outputs: PredictiveRolloutOutputs,
    *,
    flatten_bt: Callable[[Tensor], Tensor],
) -> None:
    td.set(PREDICTIVE_LATENTS_KEY, flatten_bt(outputs.latents_btHF))
    td.set(PREDICTIVE_REWARDS_KEY, flatten_bt(outputs.rewards_btH))
    td.set(PREDICTIVE_VALUES_KEY, flatten_bt(outputs.values_btH))
    for index, head_logits in enumerate(outputs.action_head_logits_btHA):
        td.set(predictive_action_head_logits_key(index), flatten_bt(head_logits))


class CognitiveSubstratePolicyConfig(PolicyArchitecture):
    """Policy config for the shared-trunk RL/pred/SF cognitive substrate."""

    class_path: str = "metta.agent.policies.cognitive_substrate.CognitiveSubstratePolicy"
    model_config = ConfigDict(populate_by_name=True)

    feature_extractor: FeatureExtractorConfig = Field(default_factory=TokenPerceiverFeatureExtractorConfig)
    pass_state_during_training: bool = True

    actor_hidden: int = Field(default=256)
    critic_hidden: int = Field(default=512)

    enable_predictive: bool = True
    enable_successor: bool = True
    enable_intrinsic_reward: bool = True
    enable_sf_coupling: bool = False

    latent_dim: int = Field(default=64, ge=1)
    predictive_hidden: int = Field(default=128, ge=1)
    predictive_horizon: int = Field(default=3, ge=1)
    action_embed_dim: int = Field(default=64, ge=1)

    phi_dim: int = Field(default=64, ge=1)
    sf_hidden: int = Field(default=128, ge=1)

    substrate_num_layers: int = Field(default=3, ge=2)
    substrate_num_inner_steps: int = Field(default=4, ge=1)
    substrate_periods: list[int] = Field(default_factory=lambda: [1, 2, 4])
    substrate_split_start_layer: int = Field(default=1, ge=1)
    substrate_cells: Optional[list[CellConfig]] = None
    substrate_stack_cfg: Optional[MultiScaleStackConfig] = None
    substrate_use_layer_norm: bool = False
    substrate_compile: bool = False

    components: List[ComponentConfig] = []
    action_probs_config: ActionProbsConfig = ActionProbsConfig(in_key="logits")

    @model_validator(mode="after")
    def _validate_substrate_schedule(self) -> "CognitiveSubstratePolicyConfig":
        if self.substrate_stack_cfg is None and len(self.substrate_periods) != self.substrate_num_layers:
            raise ValueError(
                "substrate_periods length must match substrate_num_layers when substrate_stack_cfg is not provided"
            )
        if self.enable_successor and not self.enable_predictive:
            raise ValueError("enable_successor=True requires enable_predictive=True")
        if self.enable_intrinsic_reward and not self.enable_successor:
            raise ValueError("enable_intrinsic_reward=True requires enable_successor=True")
        if self.enable_sf_coupling and not self.enable_successor:
            raise ValueError("enable_sf_coupling=True requires enable_successor=True")
        return self

    def make_policy(self, policy_env_info: PolicyEnvInterface) -> Policy:
        if self.components:
            return super().make_policy(policy_env_info)

        extractor_cfg = self.feature_extractor
        extractor_input_kind = feature_extractor_input_kind(extractor_cfg)
        extractor_out_dim = feature_extractor_output_dim(extractor_cfg)

        components: list[ComponentConfig] = []
        feature_input_key = "obs_features_input"
        if extractor_input_kind == "token":
            components.append(
                ObsShimTokensConfig(
                    in_key="env_obs",
                    out_key="obs_features_input",
                    max_tokens=token_feature_extractor_max_tokens(extractor_cfg),
                    ignore_inventory_power_tokens=token_feature_extractor_ignore_inventory_power_tokens(extractor_cfg),
                )
            )
        elif extractor_input_kind == "box":
            if policy_env_info.obs_features:
                components.append(ObsShimBoxConfig(in_key="env_obs", out_key="obs_features_input"))
            else:
                feature_input_key = "env_obs"
        else:
            raise ValueError(f"Unsupported feature extractor input kind: {extractor_input_kind}")

        components.append(
            FeatureExtractorComponentConfig(
                in_key=feature_input_key,
                out_key="obs_features",
                feature_extractor=extractor_cfg,
            )
        )

        stack_cfg = self.substrate_stack_cfg
        if stack_cfg is None:
            substrate_cells = self.substrate_cells or [AGaLiTeCellConfig(), AxonCellConfig(), sLSTMCellConfig()]
            stack_cfg = build_multiscale_stack_config(
                d_hidden=extractor_out_dim,
                num_inner_steps=self.substrate_num_inner_steps,
                periods=self.substrate_periods,
                splits=("rl", "pred", "sf"),
                split_start_layer=self.substrate_split_start_layer,
                num_layers=self.substrate_num_layers,
                layers=[substrate_cells] * self.substrate_num_layers,
                post_norm=self.substrate_use_layer_norm,
                compile_scaffolds=self.substrate_compile,
            )

        if int(stack_cfg.d_hidden) != extractor_out_dim:
            raise ValueError(
                "CognitiveSubstratePolicyConfig requires stack d_hidden to match feature extractor output dim, got "
                f"stack d_hidden={stack_cfg.d_hidden}, feature_extractor output dim={extractor_out_dim}"
            )

        components.append(
            CognitiveSubstrateTDConfig(
                in_key="obs_features",
                d_hidden=extractor_out_dim,
                stack_cfg=stack_cfg,
                pass_state_during_training=self.pass_state_during_training,
            )
        )

        if policy_env_info.vibe_action_names:
            if self.action_probs_config.vibe_in_key is None:
                self.action_probs_config = self.action_probs_config.model_copy(update={"vibe_in_key": "vibe_logits"})
        elif self.action_probs_config.vibe_in_key is not None:
            self.action_probs_config = self.action_probs_config.model_copy(update={"vibe_in_key": None})

        self.components = components
        return super().make_policy(policy_env_info)


class CognitiveSubstratePolicy(PolicyAutoBuilder):
    """Policy wrapper that adds RL, predictive, and SF boxes over the substrate component."""

    def __init__(self, policy_env_info: PolicyEnvInterface, config: CognitiveSubstratePolicyConfig | None = None):
        super().__init__(policy_env_info, config)
        if config is None:
            raise ValueError("CognitiveSubstratePolicy requires a CognitiveSubstratePolicyConfig")
        self.config = config

        state_dim = feature_extractor_output_dim(config.feature_extractor)
        num_primary_actions = int(policy_env_info.action_space.n)
        num_secondary_actions = len(policy_env_info.vibe_action_names)
        action_head_dims = [num_primary_actions]
        if num_secondary_actions > 0:
            action_head_dims.append(num_secondary_actions)

        self.decision_box = DefaultDecisionBox(
            state_dim=state_dim,
            actor_hidden=int(config.actor_hidden),
            critic_hidden=int(config.critic_hidden),
            action_head_dims=action_head_dims,
        )
        self.predictive_box: DefaultPredictiveBox | None = None
        if config.enable_predictive:
            self.predictive_box = DefaultPredictiveBox(
                state_dim=state_dim,
                latent_dim=int(config.latent_dim),
                hidden_dim=int(config.predictive_hidden),
                horizon=int(config.predictive_horizon),
                action_head_dims=action_head_dims,
                action_embed_dim=int(config.action_embed_dim),
            )
        self.successor_box: DefaultSuccessorBox | None = None
        if config.enable_successor:
            self.successor_box = DefaultSuccessorBox(
                latent_dim=int(config.latent_dim),
                sf_state_dim=state_dim,
                phi_dim=int(config.phi_dim),
                hidden_dim=int(config.sf_hidden),
                action_head_dims=action_head_dims,
                action_embed_dim=int(config.action_embed_dim),
            )
        self._num_secondary_actions = int(num_secondary_actions)
        self._recompute_total_params()

    def network(self) -> torch.nn.Module:
        return self

    def _recompute_total_params(self) -> None:
        self._total_params = sum(param.numel() for param in self.parameters() if param.requires_grad)

    def _split_action_heads(self, action: torch.Tensor) -> tuple[torch.Tensor, torch.Tensor | None]:
        if action.dim() == 1:
            return action.to(dtype=torch.long), None
        if action.dim() == 2:
            primary_actions = action[:, 0].to(dtype=torch.long)
            secondary_actions = None
            if self._num_secondary_actions > 0 and action.shape[1] > 1:
                secondary_actions = action[:, 1].to(dtype=torch.long)
            return primary_actions, secondary_actions
        if action.dim() == 3:
            flat = action.reshape(action.shape[0] * action.shape[1], action.shape[2])
            return self._split_action_heads(flat)
        raise ValueError(f"Unsupported action tensor shape {tuple(action.shape)}")

    @staticmethod
    def _flatten_bt(tensor: torch.Tensor) -> torch.Tensor:
        if tensor.dim() < 2:
            raise ValueError(f"Expected at least 2 dims for BT flattening, got {tuple(tensor.shape)}")
        return tensor.reshape(tensor.shape[0] * tensor.shape[1], *tensor.shape[2:])

    def forward(self, td: TensorDict, action: Optional[torch.Tensor] = None) -> TensorDict:
        td = self._sequential_network(td)

        rl_state = td[RL_STATE_KEY]
        pred_state = td[PRED_STATE_KEY]
        sf_state = td[SF_STATE_KEY]

        decision_outputs = self.decision_box(rl_state)
        td.set("logits", decision_outputs.action_head_logits[0])
        if len(decision_outputs.action_head_logits) > 1:
            td.set("vibe_logits", decision_outputs.action_head_logits[1])
        td.set("values", decision_outputs.values)
        td.set("h_values", decision_outputs.h_values)

        z: torch.Tensor | None = None
        if self.config.enable_predictive:
            assert self.predictive_box is not None, "predictive box must be initialized when predictive is enabled"
            z = self.predictive_box.project_latent(pred_state)
            td.set(LATENT_KEY, z)

        if self.config.enable_successor:
            assert z is not None, "successor box requires predictive latent"
            assert self.successor_box is not None, "successor box must be initialized when successor is enabled"
            successor_outputs = self.successor_box(
                z,
                sf_state,
                couple_into_pred=bool(self.config.enable_sf_coupling),
            )
            set_successor_policy_outputs(td, successor_outputs)

        self.action_probs(td, action)

        if self.config.enable_successor:
            assert self.successor_box is not None, "successor box must be initialized when successor is enabled"
            if action is None:
                primary_actions = td["actions"].to(dtype=torch.long)
                secondary_actions = td["vibe_actions"].to(dtype=torch.long) if "vibe_actions" in td else None
            else:
                primary_actions, secondary_actions = self._split_action_heads(action)
            action_head_actions: list[torch.Tensor | None] = [primary_actions]
            if secondary_actions is not None:
                action_head_actions.append(secondary_actions)
            td.set(
                "cognitive_substrate_pred_next_psi",
                self.successor_box.predict_next_psi(sf_state, action_head_actions),
            )

        if action is not None and self.config.enable_predictive:
            assert z is not None, "predictive rollout requires predictive latent"
            assert self.predictive_box is not None, "predictive box must be initialized when predictive is enabled"
            batch_size = int(td["batch"][0].item())
            time_steps = int(td["bptt"][0].item())
            primary_actions, secondary_actions = self._split_action_heads(action)
            z_btF = z.view(batch_size, time_steps, -1)
            action_head_actions_bt = [primary_actions.view(batch_size, time_steps)]
            if secondary_actions is not None:
                action_head_actions_bt.append(secondary_actions.view(batch_size, time_steps))
            pred_outputs = self.predictive_box.rollout(z_btF, action_head_actions_bt)
            set_predictive_rollout_policy_outputs(td, pred_outputs, flatten_bt=self._flatten_bt)

        if "values" in td:
            td["values"] = td["values"].flatten()
        if "h_values" in td:
            td["h_values"] = td["h_values"].flatten()
        if SUCCESSOR_REWARD_PRED_KEY in td:
            td[SUCCESSOR_REWARD_PRED_KEY] = td[SUCCESSOR_REWARD_PRED_KEY].flatten()
        return td


__all__ = [
    "LATENT_KEY",
    "PREDICTIVE_LATENTS_KEY",
    "PREDICTIVE_REWARDS_KEY",
    "PREDICTIVE_VALUES_KEY",
    "SUCCESSOR_PHI_KEY",
    "SUCCESSOR_PSI_KEY",
    "SUCCESSOR_H_KEY",
    "SUCCESSOR_REWARD_PRED_KEY",
    "PREDICTIVE_OUTPUT_KEYS",
    "predictive_action_head_logits_key",
    "set_successor_policy_outputs",
    "set_predictive_rollout_policy_outputs",
    "CognitiveSubstratePolicy",
    "CognitiveSubstratePolicyConfig",
]

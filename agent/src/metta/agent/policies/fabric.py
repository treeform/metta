from __future__ import annotations

from typing import List

from cortex.fabric import FabricConfig, FabricFamilyConfig, init_fabric
from cortex.rl.feature_extractors import (
    BoxCNNFeatureExtractorConfig,
    BoxMLPFeatureExtractorConfig,
    feature_extractor_output_dim,
)
from pydantic import ConfigDict, Field

from metta.agent.components.actor import ActionProbsConfig, ActorHeadConfig
from metta.agent.components.component_config import ComponentConfig
from metta.agent.components.fabric import (
    BoxToFabricEncoderConfig,
    FabricTDConfig,
    TokenToFabricPortsConfig,
)
from metta.agent.components.feature_extractor import FeatureExtractorComponentConfig
from metta.agent.components.misc import MLPConfig
from metta.agent.components.obs_shim import ObsShimRawBoxConfig, ObsShimTokensConfig
from metta.agent.components.obs_tokenizers import ObsAttrEmbedFourierConfig
from metta.agent.policy import Policy, PolicyArchitecture
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _default_fabric_config() -> FabricConfig:
    return FabricConfig(
        width=4,
        height=4,
        hidden_size=16,
        local_radius=1.5,
        patch_edges_per_cell=0,
        input_band_width=1,
        output_band_width=1,
        readout_pool="mean",
        default_k=1,
        k_max=2,
        cell_arrangement="x_bands",
        families={"slstm": FabricFamilyConfig(family_type="slstm")},
        cell_mix={"slstm": 1.0},
    )


class FabricPolicyConfig(PolicyArchitecture):
    class_path: str = "metta.agent.policy_auto_builder.PolicyAutoBuilder"
    model_config = ConfigDict(populate_by_name=True)

    fabric: FabricConfig = Field(default_factory=_default_fabric_config)
    pass_state_during_training: bool = True

    token_attr_embed_dim: int = Field(default=8, ge=1)
    token_num_freqs: int = Field(default=3, ge=1)
    token_ignore_inventory_power_tokens: bool = True
    token_max_tokens: int | None = None

    token_port_heads: int = Field(default=4, ge=1)
    token_port_layers: int = Field(default=2, ge=1)
    token_port_mlp_ratio: float = Field(default=4.0, gt=0.0)

    box_feature_extractor: BoxMLPFeatureExtractorConfig | BoxCNNFeatureExtractorConfig = Field(
        default_factory=BoxMLPFeatureExtractorConfig
    )

    core_out: int = Field(default=64, ge=1)
    actor_hidden: int = Field(default=256, ge=1)
    critic_hidden: int = Field(default=512, ge=1)

    components: List[ComponentConfig] = []
    action_probs_config: ActionProbsConfig = ActionProbsConfig(in_key="logits")

    def make_policy(self, policy_env_info: PolicyEnvInterface) -> Policy:
        if self.components:
            return super().make_policy(policy_env_info)

        spec = init_fabric(self.fabric)
        port_count = int(spec.input_cell_idx.numel())
        port_dim = int(spec.config.hidden_size)

        components: list[ComponentConfig] = []
        if policy_env_info.observation_kind == "tokens":
            token_feat_dim = self.token_attr_embed_dim + (4 * self.token_num_freqs) + 1
            components.extend(
                [
                    ObsShimTokensConfig(
                        in_key="env_obs",
                        out_key="obs_tokens",
                        max_tokens=self.token_max_tokens,
                        ignore_inventory_power_tokens=self.token_ignore_inventory_power_tokens,
                    ),
                    ObsAttrEmbedFourierConfig(
                        in_key="obs_tokens",
                        out_key="token_features",
                        attr_embed_dim=self.token_attr_embed_dim,
                        num_freqs=self.token_num_freqs,
                    ),
                    TokenToFabricPortsConfig(
                        in_key="token_features",
                        out_key="fabric_ports",
                        feat_dim=token_feat_dim,
                        port_count=port_count,
                        port_dim=port_dim,
                        num_heads=self.token_port_heads,
                        num_layers=self.token_port_layers,
                        mlp_ratio=self.token_port_mlp_ratio,
                    ),
                ]
            )
        elif policy_env_info.observation_kind == "box":
            box_feature_dim = int(feature_extractor_output_dim(self.box_feature_extractor))
            components.extend(
                [
                    ObsShimRawBoxConfig(in_key="env_obs", out_key="obs_features_input"),
                    FeatureExtractorComponentConfig(
                        in_key="obs_features_input",
                        out_key="obs_features",
                        feature_extractor=self.box_feature_extractor,
                    ),
                    BoxToFabricEncoderConfig(
                        in_key="obs_features",
                        out_key="fabric_ports",
                        in_features=box_feature_dim,
                        port_count=port_count,
                        port_dim=port_dim,
                    ),
                ]
            )
        else:
            raise ValueError(f"Unsupported observation kind: {policy_env_info.observation_kind}")

        components.extend(
            [
                FabricTDConfig(
                    in_key="fabric_ports",
                    out_key="core",
                    fabric=self.fabric,
                    out_features=self.core_out,
                    pass_state_during_training=self.pass_state_during_training,
                ),
                MLPConfig(
                    in_key="core",
                    out_key="actor_hidden",
                    name="actor_mlp",
                    in_features=self.core_out,
                    hidden_features=[self.actor_hidden],
                    out_features=self.actor_hidden,
                ),
                MLPConfig(
                    in_key="core",
                    out_key="values",
                    name="critic",
                    in_features=self.core_out,
                    out_features=1,
                    hidden_features=[self.critic_hidden],
                ),
                MLPConfig(
                    in_key="core",
                    out_key="h_values",
                    name="gtd_aux",
                    in_features=self.core_out,
                    out_features=1,
                    hidden_features=[self.critic_hidden],
                ),
                ActorHeadConfig(
                    in_key="actor_hidden",
                    out_key="logits",
                    input_dim=self.actor_hidden,
                    action_space="non_vibe",
                    name="actor_head",
                ),
            ]
        )
        if policy_env_info.vibe_action_names:
            components.append(
                ActorHeadConfig(
                    in_key="actor_hidden",
                    out_key="vibe_logits",
                    input_dim=self.actor_hidden,
                    action_space="vibe",
                    name="vibe_actor_head",
                )
            )
            if self.action_probs_config.vibe_in_key is None:
                self.action_probs_config = self.action_probs_config.model_copy(update={"vibe_in_key": "vibe_logits"})
        elif self.action_probs_config.vibe_in_key is not None:
            self.action_probs_config = self.action_probs_config.model_copy(update={"vibe_in_key": None})

        self.components = components
        return super().make_policy(policy_env_info)


__all__ = ["FabricPolicyConfig"]

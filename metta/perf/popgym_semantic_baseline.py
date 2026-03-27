from __future__ import annotations

from typing import Any, List, Optional, Sequence, cast

import torch
import torch.nn as nn
from cortex.cells import AxonCellConfig, CellConfig, sLSTMCellConfig
from cortex.config import MultiScaleStackConfig
from cortex.rl.feature_extractors import (
    BoxMLPFeatureExtractorConfig,
    feature_extractor_output_dim,
)
from cortex.stacks import MultiScaleStack, build_multiscale_stack_config
from pydantic import ConfigDict, Field

from metta.agent.components.actor import ActionProbsConfig, ActorHeadConfig
from metta.agent.components.component_config import ComponentConfig
from metta.agent.components.cortex import CortexTD
from metta.agent.components.feature_extractor import FeatureExtractorComponentConfig
from metta.agent.components.misc import MLPConfig
from metta.agent.components.obs_shim import ObsShimRawBoxConfig
from metta.agent.policy import Policy, PolicyArchitecture
from metta.agent.utils import resolve_torch_dtype
from mettagrid.policy.policy_env_interface import PolicyEnvInterface


def _prime_factors(value: int) -> list[int]:
    factors: list[int] = []
    remaining = int(value)
    divisor = 2
    while divisor * divisor <= remaining:
        while remaining % divisor == 0:
            factors.append(divisor)
            remaining //= divisor
        divisor += 1
    if remaining > 1:
        factors.append(remaining)
    return factors


def semantic_multiscale_periods(*, num_inner_steps: int, num_layers: int) -> tuple[int, ...]:
    if num_layers < 1:
        raise ValueError(f"num_layers must be >= 1, got {num_layers}")
    if num_inner_steps < 1:
        raise ValueError(f"num_inner_steps must be >= 1, got {num_inner_steps}")

    chain = [1]
    current = 1
    for factor in _prime_factors(num_inner_steps):
        current *= factor
        chain.append(current)

    if len(chain) >= num_layers:
        if num_layers == 1:
            return (chain[-1],)
        indices = [round(i * (len(chain) - 1) / (num_layers - 1)) for i in range(num_layers)]
        return tuple(int(chain[index]) for index in indices)

    padding = [1] * (num_layers - len(chain))
    return tuple(int(period) for period in (*padding, *chain))


def make_semantic_multiscale_stack_config(
    *,
    d_hidden: int,
    num_inner_steps: int,
    num_layers: int,
    split_name: str = "policy",
    split_start_layer: int | None = None,
    cells_per_layer: Sequence[CellConfig] | None = None,
    post_norm: bool = True,
    compile_scaffolds: bool = False,
) -> MultiScaleStackConfig:
    layer_cells = list(cells_per_layer or [AxonCellConfig(), sLSTMCellConfig()])
    periods = semantic_multiscale_periods(num_inner_steps=num_inner_steps, num_layers=num_layers)
    split_boundary = split_start_layer if split_start_layer is not None else max(1, num_layers - 1)
    return build_multiscale_stack_config(
        d_hidden=d_hidden,
        num_inner_steps=num_inner_steps,
        periods=periods,
        num_layers=num_layers,
        layers=[list(layer_cells) for _ in range(num_layers)],
        splits=[split_name],
        split_start_layer=split_boundary,
        post_norm=post_norm,
        compile_scaffolds=compile_scaffolds,
    )


class MultiScaleTDConfig(ComponentConfig):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    in_key: str
    out_key: str
    stack_cfg: MultiScaleStackConfig
    stack_output_key: str = "multiscale_split_policy_out"
    name: str = "multiscale"
    out_features: Optional[int] = None
    output_nonlinearity: str = "silu"
    key_prefix: str = "multiscale_state"
    dtype: str = "float32"
    compute_dtype: Optional[str] = None
    store_dtype: Optional[str] = None
    pass_state_during_training: bool = True

    def make_component(self, env: Any = None) -> nn.Module:
        return MultiScaleTD(config=self)


class _MultiScaleOutputAdapter(nn.Module):
    def __init__(self, *, stack: MultiScaleStack, output_key: str) -> None:
        super().__init__()
        self.stack = stack
        self.cfg = stack.cfg
        self.output_key = output_key
        if output_key != "multiscale_trunk_out":
            for param in self.stack.trunk_norm.parameters():
                param.requires_grad_(False)

    def init_state(self, batch: int, *, device: torch.device | str = "cpu", dtype: torch.dtype):
        return self.stack.init_state(batch=batch, device=device, dtype=dtype)

    def forward(self, x, state=None, **kwargs):
        kwargs.pop("route_ids", None)
        outputs, next_state = self.stack(x, state, **kwargs)
        return outputs.get(self.output_key), next_state

    def step(self, x, state=None, **kwargs):
        kwargs.pop("route_ids", None)
        outputs, next_state = self.stack.step(x, state, **kwargs)
        return outputs.get(self.output_key), next_state

    def reset_state(self, state, mask):
        return self.stack.reset_state(state, mask)


class MultiScaleTD(CortexTD):
    def __init__(self, config: MultiScaleTDConfig) -> None:
        nn.Module.__init__(self)
        self.config = config
        self.in_key = config.in_key
        self.out_key = config.out_key

        self._storage_dtype: torch.dtype = resolve_torch_dtype(config.dtype)
        compute_override = getattr(config, "compute_dtype", None)
        self._compute_dtype: Optional[torch.dtype] = (
            resolve_torch_dtype(compute_override) if compute_override is not None else None
        )

        stack = _MultiScaleOutputAdapter(
            stack=MultiScaleStack(config.stack_cfg),
            output_key=config.stack_output_key,
        )
        stack_hidden = int(stack.cfg.d_hidden)
        if self._storage_dtype is not None and self._storage_dtype is not torch.float32:
            stack = cast(_MultiScaleOutputAdapter, stack.to(dtype=self._storage_dtype))

        self.stack = stack
        self.d_hidden = stack_hidden
        self.out_features = config.out_features
        self.key_prefix = config.key_prefix

        self._state_treedef = None
        self._leaf_shapes = []
        self._rollout_store_leaves = []
        self._row_store_leaves = []
        self._rollout_id2slot = {}
        self._rollout_next_slot = 0
        self._rollout_current_state = None
        self._rollout_current_agent_slot_ids = None
        self._num_agents_per_env = None

        layers: list[nn.Module] = []
        if self.out_features is not None and self.out_features != self.d_hidden:
            layers.append(nn.Linear(self.d_hidden, self.out_features))
            layers.append(self._make_activation(self.config.output_nonlinearity))
        self._out = nn.Sequential(*layers) if layers else nn.Identity()
        if self._storage_dtype is not None and self._storage_dtype is not torch.float32:
            self._out = self._out.to(dtype=self._storage_dtype)

    def _routed_adapter_num_slots(self) -> None:
        return None

    def _resolve_agent_slot_ids_and_route_ids(
        self,
        *,
        td,
        B: int,
        TT: int,
        device: torch.device,
    ) -> tuple[torch.Tensor, None]:
        if "agent_slot_ids" not in td.keys():
            raise KeyError("MultiScaleTD requires 'agent_slot_ids' with shape [B*TT, 1]")

        agent_slot_ids_2d = cast(torch.Tensor, td["agent_slot_ids"]).to(device=device, dtype=torch.long)
        if agent_slot_ids_2d.dim() != 2 or agent_slot_ids_2d.shape[1] != 1:
            raise ValueError(f"agent_slot_ids must have shape [B*TT,1], got {tuple(agent_slot_ids_2d.shape)}")

        flat_slot_ids = agent_slot_ids_2d.reshape(-1)
        if flat_slot_ids.numel() != B * TT:
            raise ValueError(f"agent_slot_ids length {flat_slot_ids.numel()} must equal batch*bptt ({B}*{TT}={B * TT})")

        slot_ids_bt = flat_slot_ids.view(B, TT)
        agent_slot_ids = slot_ids_bt[:, 0].contiguous()
        if TT > 1 and not bool((slot_ids_bt == agent_slot_ids.unsqueeze(1)).all()):
            raise ValueError("agent_slot_ids must stay constant across timesteps within each sequence")
        return agent_slot_ids, None


class SemanticPopgymBaselineConfig(PolicyArchitecture):
    class_path: str = "metta.agent.policy_auto_builder.PolicyAutoBuilder"
    model_config = ConfigDict(populate_by_name=True)

    feature_extractor: BoxMLPFeatureExtractorConfig = Field(default_factory=BoxMLPFeatureExtractorConfig)
    multiscale_stack_cfg: MultiScaleStackConfig = Field(
        default_factory=lambda: make_semantic_multiscale_stack_config(
            d_hidden=32,
            num_inner_steps=1,
            num_layers=2,
        )
    )
    multiscale_output_key: str = "multiscale_split_policy_out"
    actor_hidden: int = Field(default=256, ge=1)
    critic_hidden: int = Field(default=512, ge=1)
    pass_state_during_training: bool = True
    components: List[ComponentConfig] = []
    action_probs_config: ActionProbsConfig = ActionProbsConfig(in_key="logits")

    def make_policy(self, policy_env_info: PolicyEnvInterface) -> Policy:
        if self.components:
            return super().make_policy(policy_env_info)
        if policy_env_info.observation_kind != "box":
            raise ValueError(
                "SemanticPopgymBaselineConfig currently supports only box observations, "
                f"got {policy_env_info.observation_kind}"
            )

        output_dim = int(feature_extractor_output_dim(self.feature_extractor))
        if int(self.multiscale_stack_cfg.d_hidden) != output_dim:
            raise ValueError(
                "SemanticPopgymBaselineConfig requires multiscale_stack_cfg.d_hidden to match "
                f"feature extractor output dim, got stack={self.multiscale_stack_cfg.d_hidden}, "
                f"feature_extractor={output_dim}"
            )

        components: list[ComponentConfig] = [
            ObsShimRawBoxConfig(in_key="env_obs", out_key="obs_features_input"),
            FeatureExtractorComponentConfig(
                in_key="obs_features_input",
                out_key="obs_features",
                feature_extractor=self.feature_extractor,
            ),
            MultiScaleTDConfig(
                in_key="obs_features",
                out_key="core",
                stack_cfg=self.multiscale_stack_cfg,
                stack_output_key=self.multiscale_output_key,
                out_features=output_dim,
                pass_state_during_training=self.pass_state_during_training,
            ),
            MLPConfig(
                in_key="core",
                out_key="actor_hidden",
                name="actor_mlp",
                in_features=output_dim,
                hidden_features=[self.actor_hidden],
                out_features=self.actor_hidden,
            ),
            MLPConfig(
                in_key="core",
                out_key="values",
                name="critic",
                in_features=output_dim,
                out_features=1,
                hidden_features=[self.critic_hidden],
            ),
            MLPConfig(
                in_key="core",
                out_key="h_values",
                name="gtd_aux",
                in_features=output_dim,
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


__all__ = [
    "MultiScaleTD",
    "MultiScaleTDConfig",
    "SemanticPopgymBaselineConfig",
    "make_semantic_multiscale_stack_config",
    "semantic_multiscale_periods",
]

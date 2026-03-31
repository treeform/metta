from __future__ import annotations

from typing import Any, Optional, cast

import torch
import torch.nn as nn
from cortex.config import MultiScaleStackConfig
from cortex.stacks import MultiScaleStack
from einops import rearrange
from pydantic import ConfigDict, model_validator
from tensordict import TensorDict

from metta.agent.components.component_config import ComponentConfig
from metta.agent.components.cortex import CortexTD, _as_boundary_mask, _as_recurrent_reset_mask
from metta.agent.utils import resolve_torch_dtype

RL_STATE_KEY = "cognitive_substrate_rl_state"
PRED_STATE_KEY = "cognitive_substrate_pred_state"
SF_STATE_KEY = "cognitive_substrate_sf_state"


class CognitiveSubstrateTDConfig(ComponentConfig):
    """Configuration for the stateful multiscale cognitive substrate component."""

    model_config = ConfigDict(arbitrary_types_allowed=True)

    in_key: str
    name: str = "cognitive_substrate"

    rl_out_key: str = RL_STATE_KEY
    pred_out_key: str = PRED_STATE_KEY
    sf_out_key: str = SF_STATE_KEY

    d_hidden: int = 128
    stack_cfg: MultiScaleStackConfig

    key_prefix: str = "cognitive_substrate_state"
    dtype: str = "float32"
    compute_dtype: Optional[str] = None
    store_dtype: Optional[str] = None

    pass_state_during_training: bool = True

    def make_component(self, env: Any = None) -> nn.Module:
        return CognitiveSubstrateTD(config=self)

    @model_validator(mode="after")
    def _apply_store_dtype_alias(self) -> "CognitiveSubstrateTDConfig":
        if self.store_dtype is None:
            return self
        if self.dtype not in ("float32", self.store_dtype):
            raise ValueError(
                "CognitiveSubstrateTDConfig found both dtype and store_dtype with conflicting values; "
                f"dtype={self.dtype}, store_dtype={self.store_dtype}"
            )
        self.dtype = self.store_dtype
        return self


class CognitiveSubstrateTD(CortexTD):
    """Stateful multiscale substrate component with TensorDict integration."""

    def __init__(self, config: CognitiveSubstrateTDConfig) -> None:
        nn.Module.__init__(self)
        self.config = config
        self.in_key = config.in_key
        self.rl_out_key = config.rl_out_key
        self.pred_out_key = config.pred_out_key
        self.sf_out_key = config.sf_out_key

        self._storage_dtype: torch.dtype = resolve_torch_dtype(config.dtype)
        compute_override = getattr(config, "compute_dtype", None)
        self._compute_dtype: Optional[torch.dtype] = (
            resolve_torch_dtype(compute_override) if compute_override is not None else None
        )

        stack = MultiScaleStack(config.stack_cfg)
        stack_hidden = int(stack.cfg.d_hidden)
        if stack_hidden != int(config.d_hidden):
            raise ValueError(
                f"CognitiveSubstrateTDConfig.d_hidden ({config.d_hidden}) does not match "
                f"stack.cfg.d_hidden ({stack_hidden})."
            )
        if set(stack.cfg.splits) != {"rl", "pred", "sf"}:
            raise ValueError(
                f"CognitiveSubstrateTD requires multiscale splits ['rl', 'pred', 'sf'], got {stack.cfg.splits}"
            )
        if self._storage_dtype is not None and self._storage_dtype is not torch.float32:
            stack = stack.to(dtype=self._storage_dtype)

        self.stack: MultiScaleStack = stack
        self.d_hidden = int(config.d_hidden)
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

    def _zero_step_init_state(self, *, batch: int, device: torch.device, dtype: torch.dtype) -> TensorDict:
        x0 = torch.zeros(batch, int(self.d_hidden), device=device, dtype=dtype)
        with torch.no_grad():
            _y, s1 = self.stack.step(x0, None)
        if s1 is None:
            raise ValueError("Cognitive substrate stack returned None state during initialization")
        return cast(TensorDict, s1)

    def _resolve_agent_slot_ids(
        self,
        *,
        td: TensorDict,
        B: int,
        TT: int,
        device: torch.device,
    ) -> torch.Tensor:
        if "agent_slot_ids" not in td.keys():
            raise KeyError("CognitiveSubstrateTD requires 'agent_slot_ids' with shape [B*TT, 1]")

        agent_slot_ids_2d = cast(torch.Tensor, td["agent_slot_ids"]).to(device=device, dtype=torch.long)
        if agent_slot_ids_2d.dim() != 2 or agent_slot_ids_2d.shape[1] != 1:
            raise ValueError(f"agent_slot_ids must have shape [B*TT, 1], got {tuple(agent_slot_ids_2d.shape)}")

        flat_slot_ids = agent_slot_ids_2d.reshape(-1)
        if flat_slot_ids.numel() != B * TT:
            raise ValueError(f"agent_slot_ids length {flat_slot_ids.numel()} must equal batch*bptt ({B}*{TT})")

        slot_ids_bt = flat_slot_ids.view(B, TT)
        agent_slot_ids = slot_ids_bt[:, 0].contiguous()
        if TT > 1 and not bool((slot_ids_bt == agent_slot_ids.unsqueeze(1)).all()):
            raise ValueError("agent_slot_ids must stay constant across timesteps within each sequence")
        return agent_slot_ids

    @torch._dynamo.disable
    def forward(self, td: TensorDict) -> TensorDict:  # type: ignore[override]
        x = td[self.in_key]
        assert x.device is not None
        assert x.dtype is not None

        device = x.device
        storage_dtype = self._storage_dtype
        compute_dtype = self._resolve_compute_dtype(x.dtype)

        TT = int(td["bptt"][0].item())
        B = int(td["batch"][0].item())

        self._init_template_if_needed(B=B, device=device, dtype=storage_dtype)
        if TT <= 0 or B <= 0:
            raise ValueError("'bptt' and 'batch' must be positive integers")
        if x.shape[0] != B * TT:
            raise ValueError(f"input length {x.shape[0]} must equal batch*bptt ({B}*{TT})")

        boundary_mask = _as_boundary_mask(td.get("dones", None), td.get("truncateds", None), B=B, TT=TT, device=device)
        resets = _as_recurrent_reset_mask(td.get("dones", None), td.get("truncateds", None), B=B, TT=TT, device=device)
        agent_slot_ids = self._resolve_agent_slot_ids(td=td, B=B, TT=TT, device=device)

        if TT == 1:
            state_prev = self._ensure_rollout_current_state(agent_slot_ids, B=B, device=device, dtype=storage_dtype)
            if isinstance(state_prev, TensorDict) and compute_dtype != storage_dtype:
                state_prev = self._cast_state_dtype(state_prev, compute_dtype)

            if "row_id" in td.keys() and "t_in_row" in td.keys():
                row_id_flat = cast(torch.Tensor, td["row_id"]).to(device=device, dtype=torch.long).view(-1)
                t_in_row_flat = cast(torch.Tensor, td["t_in_row"]).to(device=device, dtype=torch.long).view(-1)
                mask_start = t_in_row_flat == 0
                if bool(mask_start.any()):
                    idx = torch.nonzero(mask_start, as_tuple=False).reshape(-1)
                    state_sel = self._select_state_rows(cast(TensorDict, state_prev), idx)
                    if isinstance(state_sel, TensorDict) and compute_dtype != storage_dtype:
                        state_sel = self._cast_state_dtype(state_sel, storage_dtype)
                    row_ids_sel = row_id_flat[idx]
                    self._scatter_state_by_slots_list(
                        cast(TensorDict, state_sel), row_ids_sel, store=self._row_store_leaves
                    )

            x_step = x.view(B, -1) if x.dtype is compute_dtype else x.view(B, -1).to(compute_dtype)
            outputs, state_next = self.stack.step(x_step, state_prev, resets=resets)
            if boundary_mask is not None and isinstance(state_next, TensorDict) and bool(boundary_mask.any()):
                state_next = cast(TensorDict, self.stack.reset_state(state_next, boundary_mask))
            self._rollout_current_state = (
                self._cast_state_dtype(state_next, storage_dtype) if isinstance(state_next, TensorDict) else state_next
            )
            self._set_output_keys(td, outputs, batch_size=B, time_steps=1)
            return td

        if self.config.pass_state_during_training:
            if "row_id" not in td.keys():
                raise KeyError(
                    "CognitiveSubstrateTD training path (TT>1) requires 'row_id' when pass_state_during_training=True"
                )
            row_tensor = cast(torch.Tensor, td["row_id"]).to(device=device, dtype=torch.long)
            if row_tensor.numel() != B * TT:
                raise ValueError("row_id must contain exactly B*TT elements")
            row_ids = row_tensor.view(B, TT)[:, 0]
            state0 = self._gather_state_by_slots_list(
                row_ids,
                store=self._row_store_leaves,
                B=B,
                device=device,
                dtype=storage_dtype,
            )
            if isinstance(state0, TensorDict) and compute_dtype != storage_dtype:
                state0 = self._cast_state_dtype(state0, compute_dtype)
        else:
            state0 = None

        x_seq = rearrange(x, "(b t) h -> b t h", b=B, t=TT)
        if x_seq.dtype is not compute_dtype:
            x_seq = x_seq.to(compute_dtype)
        outputs, _ = self.stack(x_seq, state0, resets=resets)
        self._set_output_keys(td, outputs, batch_size=B, time_steps=TT)
        return td

    def _set_output_keys(self, td: TensorDict, outputs: TensorDict, *, batch_size: int, time_steps: int) -> None:
        if time_steps == 1:
            td.set(self.rl_out_key, outputs["multiscale_split_rl_out"].reshape(batch_size, -1))
            td.set(self.pred_out_key, outputs["multiscale_split_pred_out"].reshape(batch_size, -1))
            td.set(self.sf_out_key, outputs["multiscale_split_sf_out"].reshape(batch_size, -1))
            return

        td.set(self.rl_out_key, rearrange(outputs["multiscale_split_rl_out"], "b t h -> (b t) h"))
        td.set(self.pred_out_key, rearrange(outputs["multiscale_split_pred_out"], "b t h -> (b t) h"))
        td.set(self.sf_out_key, rearrange(outputs["multiscale_split_sf_out"], "b t h -> (b t) h"))


__all__ = [
    "RL_STATE_KEY",
    "PRED_STATE_KEY",
    "SF_STATE_KEY",
    "CognitiveSubstrateTD",
    "CognitiveSubstrateTDConfig",
]

from __future__ import annotations

import math
from typing import Any, Collection, Dict, Hashable, Iterable, List, Optional, Tuple, cast

import einops
import optree
import torch
import torch.nn as nn
from cortex.fabric import FabricConfig, FabricRuntime, init_fabric
from optree import PyTree, PyTreeSpec
from pydantic import ConfigDict, Field, model_validator
from tensordict import TensorDict, TensorDictBase
from torchrl.data import Composite, UnboundedDiscrete

from metta.agent.components.component_config import ComponentConfig
from metta.agent.components.cortex import _as_boundary_mask, _as_recurrent_reset_mask
from metta.agent.utils import resolve_torch_dtype

FlatKey = str


def _td_flatten(node: TensorDictBase) -> Tuple[Iterable[Any], tuple]:
    td = cast(TensorDict, node)
    keys = tuple(td.keys())
    children = [td.get(k) for k in keys]
    meta = (
        keys,
        tuple(td.batch_size) if not isinstance(td.batch_size, tuple) else td.batch_size,
        getattr(td, "device", None),
        td.__class__,
    )
    return children, meta


def _td_unflatten(meta: Hashable, children: Iterable[Any]) -> Collection[Any]:
    if not isinstance(meta, tuple) or len(meta) != 4:
        raise ValueError("Expected 4-tuple metadata for TensorDict pytree node")

    keys, meta_batch_size, _meta_device, td_type = meta
    children_list = list(children)
    data = {k: c for k, c in zip(keys, children_list, strict=False)}
    inferred_bs: Optional[Tuple[int, ...]] = None
    for child in children_list:
        if isinstance(child, TensorDictBase):
            inferred_bs = tuple(child.batch_size)  # type: ignore[assignment]
            break
        if isinstance(child, torch.Tensor):
            inferred_bs = (int(child.shape[0]),)
            break
    if inferred_bs is None:
        inferred_bs = tuple(meta_batch_size) if isinstance(meta_batch_size, tuple) else meta_batch_size
    return cast(Collection[Any], td_type(data, batch_size=inferred_bs))


_REGISTERED_TD_NODE = globals().get("_REGISTERED_TD_NODE", False)
if not _REGISTERED_TD_NODE:
    try:
        optree.register_pytree_node(TensorDictBase, _td_flatten, _td_unflatten, namespace="torch")  # type: ignore[arg-type]
    except ValueError as exc:
        if "already registered" not in str(exc):
            raise
    _REGISTERED_TD_NODE = True


class TokenToFabricPortsConfig(ComponentConfig):
    in_key: str
    out_key: str
    feat_dim: int
    port_count: int
    port_dim: int
    num_heads: int = Field(default=4, ge=1)
    num_layers: int = Field(default=2, ge=1)
    mlp_ratio: float = Field(default=4.0, gt=0.0)
    use_mask: bool = True
    name: str = "token_to_fabric_ports"

    def make_component(self, env: Any = None) -> nn.Module:
        return TokenToFabricPorts(config=self)


class TokenToFabricPorts(nn.Module):
    """Perceiver-style token-to-port adapter with pre-norm residual blocks."""

    def __init__(self, config: TokenToFabricPortsConfig) -> None:
        super().__init__()
        self.config = config
        self._feat_dim = int(config.feat_dim)
        self._port_count = int(config.port_count)
        self._port_dim = int(config.port_dim)
        self._num_heads = int(config.num_heads)
        self._num_layers = int(config.num_layers)
        self._mlp_ratio = float(config.mlp_ratio)
        self._use_mask = bool(config.use_mask)

        if self._port_dim % self._num_heads != 0:
            raise ValueError("port_dim must be divisible by num_heads")

        self._head_dim = self._port_dim // self._num_heads

        self.port_queries = nn.Parameter(torch.empty(1, self._port_count, self._port_dim))
        nn.init.trunc_normal_(self.port_queries, std=0.02)

        self.token_norm = nn.LayerNorm(self._feat_dim)
        self.kv_proj = nn.Linear(self._feat_dim, 2 * self._port_dim, bias=False)

        self.layers = nn.ModuleList()
        hidden_dim = int(self._port_dim * self._mlp_ratio)
        for _ in range(self._num_layers):
            layer = nn.ModuleDict(
                {
                    "port_norm": nn.LayerNorm(self._port_dim),
                    "q_proj": nn.Linear(self._port_dim, self._port_dim, bias=False),
                    "attn_out_proj": nn.Linear(self._port_dim, self._port_dim),
                    "mlp_norm": nn.LayerNorm(self._port_dim),
                    "mlp": nn.Sequential(
                        nn.Linear(self._port_dim, hidden_dim),
                        nn.GELU(),
                        nn.Linear(hidden_dim, self._port_dim),
                    ),
                }
            )
            attn_out_proj = cast(nn.Linear, layer["attn_out_proj"])
            nn.init.zeros_(attn_out_proj.weight)
            if attn_out_proj.bias is None:
                raise ValueError("attn_out_proj must include a bias term")
            nn.init.zeros_(attn_out_proj.bias)
            mlp = cast(nn.Sequential, layer["mlp"])
            mlp_out = cast(nn.Linear, mlp[-1])
            nn.init.zeros_(mlp_out.weight)
            nn.init.zeros_(mlp_out.bias)
            self.layers.append(layer)

        self.final_norm = nn.LayerNorm(self._port_dim)

    def forward(self, td: TensorDict) -> TensorDict:
        tokens = td[self.config.in_key]
        key_mask = td.get("obs_mask")
        if self._use_mask and key_mask is not None:
            key_mask = key_mask.to(dtype=torch.bool)
        else:
            key_mask = None

        tokens_norm = self.token_norm(tokens)
        k, v = self.kv_proj(tokens_norm).chunk(2, dim=-1)
        ports = self.port_queries.expand(tokens.shape[0], -1, -1)

        for raw_layer in self.layers:
            layer = cast(nn.ModuleDict, raw_layer)
            attn_out = self._cross_attention(
                q=layer["q_proj"](layer["port_norm"](ports)),
                k=k,
                v=v,
                key_mask=key_mask,
            )
            ports = ports + layer["attn_out_proj"](attn_out)
            ports = ports + layer["mlp"](layer["mlp_norm"](ports))

        td[self.config.out_key] = self.final_norm(ports)
        return td

    def _cross_attention(
        self,
        *,
        q: torch.Tensor,
        k: torch.Tensor,
        v: torch.Tensor,
        key_mask: torch.Tensor | None,
    ) -> torch.Tensor:
        q_heads = einops.rearrange(q, "b n (h d) -> b h n d", h=self._num_heads)
        k_heads = einops.rearrange(k, "b m (h d) -> b h m d", h=self._num_heads)
        v_heads = einops.rearrange(v, "b m (h d) -> b h m d", h=self._num_heads)

        logits = torch.matmul(q_heads.float(), k_heads.float().transpose(-2, -1)) / math.sqrt(float(self._head_dim))
        if key_mask is not None:
            valid = ~key_mask.view(key_mask.shape[0], 1, 1, key_mask.shape[1])
            logits = logits.masked_fill(~valid, float("-inf"))
        else:
            valid = None

        weights = torch.softmax(logits, dim=-1)
        if valid is not None:
            weights = torch.where(valid, weights, torch.zeros_like(weights))
            has_valid = valid.any(dim=-1, keepdim=True)
            weights = torch.where(has_valid, weights, torch.zeros_like(weights))
        attn = torch.matmul(weights.to(dtype=v_heads.dtype), v_heads)
        return einops.rearrange(attn, "b h n d -> b n (h d)")


class BoxToFabricEncoderConfig(ComponentConfig):
    in_key: str
    out_key: str
    in_features: int
    port_count: int
    port_dim: int
    use_layer_norm: bool = True
    name: str = "box_to_fabric_encoder"

    def make_component(self, env: Any = None) -> nn.Module:
        return BoxToFabricEncoder(config=self)


class BoxToFabricEncoder(nn.Module):
    def __init__(self, config: BoxToFabricEncoderConfig) -> None:
        super().__init__()
        self.config = config
        self._port_count = int(config.port_count)
        self._port_dim = int(config.port_dim)
        self.norm = nn.LayerNorm(config.in_features) if config.use_layer_norm else nn.Identity()
        self.proj = nn.Linear(config.in_features, self._port_count * self._port_dim)

    def forward(self, td: TensorDict) -> TensorDict:
        x = self.norm(td[self.config.in_key])
        y = self.proj(x).view(x.shape[0], self._port_count, self._port_dim)
        td[self.config.out_key] = y
        return td


class FabricTDConfig(ComponentConfig):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    in_key: str
    out_key: str
    fabric: FabricConfig
    name: str = "fabric"
    out_features: Optional[int] = None
    output_nonlinearity: str = "silu"
    key_prefix: str = "fabric_state"
    dtype: str = "float32"
    compute_dtype: Optional[str] = None
    store_dtype: Optional[str] = None
    pass_state_during_training: bool = True

    def make_component(self, env: Any = None) -> nn.Module:
        return FabricTD(config=self)

    @model_validator(mode="after")
    def _apply_store_dtype_alias(self) -> "FabricTDConfig":
        if self.store_dtype is None:
            return self
        if self.dtype not in ("float32", self.store_dtype):
            raise ValueError(
                "FabricTDConfig found both dtype and store_dtype with conflicting values; "
                f"dtype={self.dtype}, store_dtype={self.store_dtype}"
            )
        self.dtype = self.store_dtype
        return self


class FabricTD(nn.Module):
    """TensorDict wrapper around FabricRuntime with rollout and replay state handling."""

    def __init__(self, config: FabricTDConfig) -> None:
        super().__init__()
        self.config = config
        self.in_key = config.in_key
        self.out_key = config.out_key

        self._storage_dtype: torch.dtype = resolve_torch_dtype(config.dtype)
        compute_override = getattr(config, "compute_dtype", None)
        self._compute_dtype: Optional[torch.dtype] = (
            resolve_torch_dtype(compute_override) if compute_override is not None else None
        )

        self.runtime = FabricRuntime(init_fabric(config.fabric))
        if self._storage_dtype is not torch.float32:
            self.runtime = self.runtime.to(dtype=self._storage_dtype)
        # Metta drives FabricRuntime through direct boundary_input only, so the generic
        # input projection path is intentionally unused here and must not participate
        # in DDP gradient reduction.
        self.runtime.input_proj.weight.requires_grad_(False)
        # Mean/flatten readout modes bypass the learned readout-query pooling path.
        if self.runtime.config.readout_pool in {"mean", "flatten"}:
            self.runtime.readout_query.requires_grad_(False)

        self.hidden_size = int(self.runtime.hidden_size)
        input_cell_idx = cast(torch.Tensor, self.runtime.input_cell_idx)
        self.port_count = int(input_cell_idx.numel())
        self.out_features = config.out_features
        self.key_prefix = config.key_prefix

        self._state_treedef: Optional[PyTreeSpec] = None
        self._leaf_shapes: List[Tuple[int, ...]] = []

        layers: List[nn.Module] = []
        if self.out_features is not None and self.out_features != self.hidden_size:
            layers.append(nn.Linear(self.hidden_size, self.out_features))
            layers.append(self._make_activation(self.config.output_nonlinearity))
        self._out: nn.Module = nn.Sequential(*layers) if layers else nn.Identity()
        if self._storage_dtype is not torch.float32:
            self._out = self._out.to(dtype=self._storage_dtype)

        self._rollout_store_leaves: List[torch.Tensor] = []
        self._row_store_leaves: List[torch.Tensor] = []
        self._rollout_id2slot: Dict[int, int] = {}
        self._rollout_next_slot = 0
        self._rollout_current_state: Optional[TensorDict] = None
        self._rollout_current_agent_slot_ids: Optional[torch.Tensor] = None

    def _init_template_if_needed(self, *, batch: int, device: torch.device, dtype: torch.dtype) -> None:
        if self._state_treedef is not None:
            return
        state = self._runtime_state_to_store(self.runtime.init_state(batch=batch, device=device, dtype=dtype))
        self._adopt_template_from_state(state)

    def _adopt_template_from_state(self, state: TensorDictBase) -> None:
        leaves, treedef = optree.tree_flatten(state, namespace="torch")  # type: ignore[arg-type]
        self._state_treedef = treedef
        self._leaf_shapes = [tuple(leaf.shape[1:]) for leaf in leaves if isinstance(leaf, torch.Tensor)]
        self._rollout_store_leaves = []
        self._row_store_leaves = []

    def _resolve_compute_dtype(self, caller_dtype: torch.dtype) -> torch.dtype:
        if self._compute_dtype is not None:
            return self._compute_dtype
        return self._storage_dtype if hasattr(self, "_storage_dtype") else caller_dtype

    def _cast_state_dtype(self, state: TensorDictBase, dtype: torch.dtype) -> TensorDict:
        leaves, treedef = optree.tree_flatten(state, namespace="torch")  # type: ignore[arg-type]
        casted: List[Any] = []
        for leaf in leaves:
            casted.append(leaf.to(dtype) if isinstance(leaf, torch.Tensor) else leaf)
        return cast(TensorDict, optree.tree_unflatten(treedef, casted))

    def _runtime_state_to_store(self, state: TensorDictBase) -> TensorDict:
        out = TensorDict({}, batch_size=[], device=state.device)
        for key in state.keys():
            value = state.get(key)
            if isinstance(value, TensorDictBase):
                out[key] = self._swap_family_batch_axes(value)
            else:
                out[key] = value
        return out

    def _store_state_to_runtime(self, state: TensorDictBase) -> TensorDict:
        out = TensorDict({}, batch_size=[], device=state.device)
        for key in state.keys():
            value = state.get(key)
            if isinstance(value, TensorDictBase):
                out[key] = self._swap_family_batch_axes(value)
            else:
                out[key] = value
        return out

    def _swap_family_batch_axes(self, state: TensorDictBase) -> TensorDict:
        batch_size = tuple(state.batch_size)
        if len(batch_size) >= 2:
            swapped_batch_size = torch.Size((batch_size[1], batch_size[0], *batch_size[2:]))
        else:
            swapped_batch_size = torch.Size(batch_size)
        out = TensorDict({}, batch_size=swapped_batch_size, device=state.device)
        for key in state.keys():
            value = state.get(key)
            if isinstance(value, TensorDictBase):
                out[key] = self._swap_family_batch_axes(value)
            elif torch.is_tensor(value) and value.dim() >= 2:
                out[key] = value.transpose(0, 1).contiguous()
            else:
                out[key] = value
        return out

    def _resolve_agent_slot_ids(self, *, td: TensorDict, B: int, TT: int, device: torch.device) -> torch.Tensor:
        if "agent_slot_ids" not in td.keys():
            raise KeyError("FabricTD requires 'agent_slot_ids' with shape [B*TT, 1]")

        agent_slot_ids_2d = cast(torch.Tensor, td["agent_slot_ids"]).to(device=device, dtype=torch.long)
        if agent_slot_ids_2d.dim() != 2 or agent_slot_ids_2d.shape[1] != 1:
            raise ValueError(f"agent_slot_ids must have shape [B*TT,1], got {tuple(agent_slot_ids_2d.shape)}")

        flat_slot_ids = agent_slot_ids_2d.reshape(-1)
        if flat_slot_ids.numel() != B * TT:
            raise ValueError(f"agent_slot_ids length {flat_slot_ids.numel()} must equal batch*bptt ({B}*{TT})")

        slot_ids_bt = flat_slot_ids.view(B, TT)
        agent_slot_ids = slot_ids_bt[:, 0].contiguous()
        if TT > 1 and not bool((slot_ids_bt == agent_slot_ids.unsqueeze(1)).all()):
            raise ValueError("agent_slot_ids must stay constant across timesteps within each sequence")
        return agent_slot_ids

    @torch._dynamo.disable
    def forward(self, td: TensorDict) -> TensorDict:
        x = td[self.in_key]
        assert x.device is not None
        assert x.dtype is not None

        if x.dim() != 3:
            raise ValueError(f"FabricTD expects input ports with shape [B*TT,P,H], got {tuple(x.shape)}")
        if x.shape[1] != self.port_count or x.shape[2] != self.hidden_size:
            raise ValueError(
                f"FabricTD expected port shape [*,{self.port_count},{self.hidden_size}], got {tuple(x.shape)}"
            )

        device = x.device
        storage_dtype = self._storage_dtype
        compute_dtype = self._resolve_compute_dtype(x.dtype)

        TT = int(td["bptt"][0].item())
        B = int(td["batch"][0].item())
        if TT <= 0 or B <= 0:
            raise ValueError("'bptt' and 'batch' must be positive integers")
        if x.shape[0] != B * TT:
            raise ValueError(f"input length {x.shape[0]} must equal batch*bptt ({B}*{TT})")

        self._init_template_if_needed(batch=B, device=device, dtype=storage_dtype)

        boundary_mask = _as_boundary_mask(td.get("dones", None), td.get("truncateds", None), B=B, TT=TT, device=device)
        resets = _as_recurrent_reset_mask(td.get("dones", None), td.get("truncateds", None), B=B, TT=TT, device=device)
        agent_slot_ids = self._resolve_agent_slot_ids(td=td, B=B, TT=TT, device=device)

        if TT == 1:
            state_prev_store = self._ensure_rollout_current_state(
                agent_slot_ids,
                B=B,
                device=device,
                dtype=storage_dtype,
            )
            state_prev = self._store_state_to_runtime(state_prev_store)
            if compute_dtype != storage_dtype:
                state_prev = self._cast_state_dtype(state_prev, compute_dtype)

            if "row_id" in td.keys() and "t_in_row" in td.keys():
                row_id_flat = cast(torch.Tensor, td["row_id"]).to(device=device, dtype=torch.long).view(-1)
                t_in_row_flat = cast(torch.Tensor, td["t_in_row"]).to(device=device, dtype=torch.long).view(-1)
                mask_start = t_in_row_flat == 0
                if bool(mask_start.any()):
                    idx = torch.nonzero(mask_start, as_tuple=False).reshape(-1)
                    state_sel = self._select_state_rows(state_prev_store, idx)
                    row_ids_sel = row_id_flat[idx]
                    self._scatter_state_by_slots_list(
                        cast(TensorDictBase, state_sel),
                        row_ids_sel,
                        store=self._row_store_leaves,
                    )

            boundary_step = x.view(B, self.port_count, self.hidden_size)
            if boundary_step.dtype != compute_dtype:
                boundary_step = boundary_step.to(compute_dtype)

            y_cells, state_next = self.runtime.forward_cells(
                boundary_input=boundary_step,
                state=state_prev,
                resets=resets,
                k=int(self.runtime.config.default_k),
                mode="stream",
            )
            if boundary_mask is not None and bool(boundary_mask.any()):
                state_next = cast(TensorDict, self.runtime.reset_state(state_next, boundary_mask))
            if state_next is None:
                raise RuntimeError("FabricRuntime.forward_cells must return state for FabricTD")
            state_next_store = self._runtime_state_to_store(state_next)
            self._rollout_current_state = (
                self._cast_state_dtype(state_next_store, storage_dtype)
                if compute_dtype != storage_dtype
                else state_next_store
            )
            core = self.runtime._readout(y_cells.unsqueeze(1)).squeeze(1)
            y = self._out(core)
            if y.dtype != x.dtype:
                y = y.to(x.dtype)
            td.set(self.out_key, y.reshape(B * TT, -1))
            return td

        if self.config.pass_state_during_training:
            if "row_id" not in td.keys():
                raise KeyError("FabricTD training path (TT>1) requires 'row_id' when pass_state_during_training=True")
            row_tensor = cast(torch.Tensor, td["row_id"]).to(device=device, dtype=torch.long)
            if row_tensor.numel() != B * TT:
                raise ValueError("row_id must contain exactly B*TT elements")
            row_ids = row_tensor.view(B, TT)[:, 0]
            state0_store = self._gather_state_by_slots_list(
                row_ids, store=self._row_store_leaves, B=B, device=device, dtype=storage_dtype
            )
            state0 = self._store_state_to_runtime(state0_store)
            if compute_dtype != storage_dtype:
                state0 = self._cast_state_dtype(state0, compute_dtype)
        else:
            state0 = None

        boundary_seq = einops.rearrange(x, "(b t) p h -> b t p h", b=B, t=TT)
        if boundary_seq.dtype != compute_dtype:
            boundary_seq = boundary_seq.to(compute_dtype)

        y_cells, _ = self.runtime.forward_cells(
            boundary_input=boundary_seq,
            state=state0,
            resets=resets,
            k=int(self.runtime.config.default_k),
            mode="stream",
        )
        y_seq = self._out(self.runtime._readout(y_cells))
        if y_seq.dtype != x.dtype:
            y_seq = y_seq.to(x.dtype)
        td.set(self.out_key, einops.rearrange(y_seq, "b t h -> (b t) h"))
        return td

    def experience_keys(self) -> Dict[FlatKey, torch.Size]:
        return {
            "agent_slot_ids": torch.Size([1]),
            "row_id": torch.Size([]),
            "t_in_row": torch.Size([]),
            "dones": torch.Size([]),
            "truncateds": torch.Size([]),
        }

    def reset_memory(self) -> None:
        return

    def get_memory(self) -> Dict[str, Dict[str, List[torch.Tensor]]]:
        return {
            "rollout_store": {"leaves": list(self._rollout_store_leaves)},
            "row_store": {"leaves": list(self._row_store_leaves)},
        }

    def set_memory(self, memory) -> None:  # type: ignore[override]
        self._rollout_store_leaves = list(memory.get("rollout_store", {}).get("leaves", []))
        self._row_store_leaves = list(memory.get("row_store", {}).get("leaves", []))

    def get_agent_experience_spec(self) -> Composite:
        spec_dict: Dict[str, UnboundedDiscrete] = {}
        for key, shape in self.experience_keys().items():
            dtype = torch.long if key in ("agent_slot_ids", "row_id", "t_in_row") else torch.float32
            spec_dict[key] = UnboundedDiscrete(shape=torch.Size(shape), dtype=dtype)
        return Composite(spec_dict)

    def _ensure_store_capacity_list(
        self,
        store: List[torch.Tensor],
        min_slots: int,
        *,
        device: torch.device,
        dtype: torch.dtype,
    ) -> None:
        cur_cap = int(store[0].shape[0]) if store else 0
        new_cap = cur_cap
        if cur_cap < min_slots:
            new_cap = max(min_slots, max(1, cur_cap * 2))
        if not store:
            for shape in self._leaf_shapes:
                store.append(torch.zeros((max(1, new_cap), *shape), device=device, dtype=dtype))
            return
        if new_cap != cur_cap:
            for i, old in enumerate(store):
                new = torch.zeros((new_cap, *old.shape[1:]), device=device, dtype=dtype)
                new[: old.shape[0]].copy_(old.to(device=device, dtype=dtype))
                store[i] = new
        else:
            for i, old in enumerate(store):
                if old.device != device or old.dtype != dtype:
                    store[i] = old.to(device=device, dtype=dtype)

    def _gather_state_by_slots_list(
        self,
        slot_ids: torch.Tensor,
        *,
        store: List[torch.Tensor],
        B: int,
        device: torch.device,
        dtype: torch.dtype,
    ) -> TensorDict:
        if self._state_treedef is None:
            return TensorDict({}, batch_size=[B], device=device)

        if slot_ids.numel() == 0:
            leaves = [torch.zeros((B, *shape), device=device, dtype=dtype) for shape in self._leaf_shapes]
            return cast(TensorDict, optree.tree_unflatten(self._state_treedef, leaves))

        if slot_ids.dim() != 1:
            slot_ids = slot_ids.reshape(-1)
        valid_mask = slot_ids >= 0
        slot_ids_clamped = slot_ids.clamp_min(0)
        max_slot = int(slot_ids_clamped.max().item()) + 1 if slot_ids_clamped.numel() > 0 else 0
        self._ensure_store_capacity_list(store, max_slot, device=device, dtype=dtype)

        gathered_leaves: List[torch.Tensor] = []
        for src in store:
            gathered = src.index_select(0, slot_ids_clamped)
            if not bool(valid_mask.all()):
                gathered[~valid_mask] = 0
            gathered_leaves.append(gathered.to(dtype=dtype, device=device))
        return cast(TensorDict, optree.tree_unflatten(self._state_treedef, gathered_leaves))

    def _scatter_state_by_slots_list(
        self,
        state: TensorDictBase,
        slot_ids: torch.Tensor,
        *,
        store: List[torch.Tensor],
    ) -> None:
        if slot_ids.numel() == 0:
            return
        if slot_ids.dim() != 1:
            slot_ids = slot_ids.reshape(-1)
        max_slot = int(slot_ids.max().item()) + 1
        leaves, _ = optree.tree_flatten(state, namespace="torch")  # type: ignore[arg-type]
        assert all(isinstance(leaf, torch.Tensor) for leaf in leaves), "Fabric state leaves must be tensors"
        leaf_device = leaves[0].device if leaves else torch.device("cpu")
        storage_dtype = self._storage_dtype if hasattr(self, "_storage_dtype") else leaves[0].dtype
        self._ensure_store_capacity_list(store, max_slot, device=leaf_device, dtype=storage_dtype)
        for leaf, dest in zip(leaves, store, strict=False):
            dest.index_copy_(0, slot_ids, leaf.to(dtype=dest.dtype).detach())

    def _select_state_rows(self, state: TensorDictBase, idx: torch.Tensor) -> PyTree[torch.Tensor]:
        if idx.dim() != 1:
            idx = idx.reshape(-1)
        leaves, _ = optree.tree_flatten(state, namespace="torch")  # type: ignore[arg-type]
        sel_leaves = [leaf.index_select(0, idx) for leaf in leaves]
        assert self._state_treedef is not None
        return optree.tree_unflatten(self._state_treedef, sel_leaves)

    def _flush_rollout_current_to_store(self) -> None:
        if self._rollout_current_state is not None and self._rollout_current_agent_slot_ids is not None:
            slots = self._map_ids_to_slots(
                self._rollout_current_agent_slot_ids,
                self._rollout_id2slot,
                create_missing=True,
            )
            self._scatter_state_by_slots_list(self._rollout_current_state, slots, store=self._rollout_store_leaves)

    def _ensure_rollout_current_state(
        self,
        agent_slot_ids_long: torch.Tensor,
        *,
        B: int,
        device: torch.device,
        dtype: torch.dtype,
    ) -> TensorDict:
        if (
            self._rollout_current_state is not None
            and self._rollout_current_agent_slot_ids is not None
            and self._rollout_current_agent_slot_ids.numel() == agent_slot_ids_long.numel()
            and torch.equal(self._rollout_current_agent_slot_ids, agent_slot_ids_long)
        ):
            return self._rollout_current_state

        self._flush_rollout_current_to_store()
        slots = self._map_ids_to_slots(agent_slot_ids_long, self._rollout_id2slot, create_missing=False)
        state_prev = self._gather_state_by_slots_list(
            slots, store=self._rollout_store_leaves, B=B, device=device, dtype=dtype
        )
        self._rollout_current_state = state_prev
        self._rollout_current_agent_slot_ids = agent_slot_ids_long.detach().clone()
        return state_prev

    def _map_ids_to_slots(
        self,
        ids_long: torch.Tensor,
        mapping: Dict[int, int],
        *,
        create_missing: bool,
    ) -> torch.Tensor:
        ids_list = ids_long.detach().view(-1).tolist()
        out: List[int] = []
        if create_missing:
            next_slot = self._rollout_next_slot
            for raw_id in ids_list:
                entity_id = int(raw_id)
                slot = mapping.get(entity_id)
                if slot is None:
                    slot = next_slot
                    mapping[entity_id] = slot
                    next_slot += 1
                out.append(slot)
            self._rollout_next_slot = next_slot
        else:
            for raw_id in ids_list:
                out.append(mapping.get(int(raw_id), -1))
        return torch.tensor(out, device=ids_long.device, dtype=torch.long)

    @staticmethod
    def _make_activation(name: str) -> nn.Module:
        normalized = name.lower()
        if normalized in ("silu", "swish"):
            return nn.SiLU()
        if normalized == "relu":
            return nn.ReLU()
        if normalized == "tanh":
            return nn.Tanh()
        if normalized in ("linear", "identity"):
            return nn.Identity()
        raise ValueError(f"Unsupported output_nonlinearity '{name}'")


__all__ = [
    "BoxToFabricEncoder",
    "BoxToFabricEncoderConfig",
    "FabricTD",
    "FabricTDConfig",
    "TokenToFabricPorts",
    "TokenToFabricPortsConfig",
]

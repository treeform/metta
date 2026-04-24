"""CUDA implementation of the dinky scripted teacher agent."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import torch
from cogsguard.missions.machina_1 import MACHINA_1_MAP_BUILDER
from torch.utils.cpp_extension import load

from metta.rl.training.cuda_teacher import register_cuda_teacher
from mettagrid.policy.policy import AgentPolicy, MultiAgentPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Action, AgentObservation

CUDA_DIR = Path(__file__).parent


def _machina1_playable_map_size() -> tuple[int, int]:
    map_w = MACHINA_1_MAP_BUILDER.width
    map_h = MACHINA_1_MAP_BUILDER.height
    assert map_w is not None
    assert map_h is not None
    border_width = MACHINA_1_MAP_BUILDER.border_width
    return map_w + 2 * border_width, map_h + 2 * border_width


DEFAULT_CINKY_MAP_W, DEFAULT_CINKY_MAP_H = _machina1_playable_map_size()
_MAX_CINKY_SCRATCH_DIM = 256
_DINKY_ASTAR_MAX_EXPAND = 20_000
_DINKY_BFS_MAX = 3_000
_DINKY_HEAP_ENTRY_BYTES = 8


def _sources_hash() -> str:
    """Hash all CUDA source files to detect changes."""
    h = hashlib.md5()
    for pattern in ("*.cu", "kernels/*.cuh"):
        for f in sorted(CUDA_DIR.glob(pattern)):
            h.update(f.read_bytes())
    return h.hexdigest()


def _get_feat(feat: dict, key: str) -> int:
    return feat.get(key, -1)


def _get_tag(tag: dict, key: str) -> int:
    for variant in (key, f"type:{key}", f"type:c:{key}"):
        if variant in tag:
            return tag[variant]
    return -2


def _get_act(act: dict, key: str, default: int = 0) -> int:
    return act.get(key, default)


def _resolve_cinky_map_size(
    policy_uri: str,
    *,
    map_w: int = DEFAULT_CINKY_MAP_W,
    map_h: int = DEFAULT_CINKY_MAP_H,
) -> tuple[int, int]:
    if not policy_uri:
        return map_w, map_h
    qs = parse_qs(urlparse(policy_uri).query)
    if "map_w" in qs:
        map_w = int(qs["map_w"][0])
    if "map_h" in qs:
        map_h = int(qs["map_h"][0])
    return map_w, map_h


def _validate_cinky_map_size(map_w: int, map_h: int) -> tuple[int, int]:
    if map_w > _MAX_CINKY_SCRATCH_DIM or map_h > _MAX_CINKY_SCRATCH_DIM:
        raise ValueError(
            f"cinky scratch buffers support map dimensions up to {_MAX_CINKY_SCRATCH_DIM}, got {map_w}x{map_h}"
        )
    return map_w, map_h


def _cinky_map_table_capacity(map_w: int, map_h: int) -> int:
    entry_count = map_w * map_h
    slots_needed = entry_count + entry_count // 2 + 4
    size = 1
    while size < slots_needed:
        size <<= 1
    return size


@register_cuda_teacher("cinky")
class CudaDinkyPolicy(MultiAgentPolicy):
    short_names = ["cinky"]

    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: str = "cuda",
        map_w: int = DEFAULT_CINKY_MAP_W,
        map_h: int = DEFAULT_CINKY_MAP_H,
        policy_uri: str = "",
        **kwargs,
    ):
        map_w, map_h = _resolve_cinky_map_size(policy_uri, map_w=map_w, map_h=map_h)
        map_w, map_h = _validate_cinky_map_size(map_w, map_h)
        super().__init__(policy_env_info, device=device)
        self.device = torch.device(device if torch.cuda.is_available() else "cpu")
        self._map_w = map_w
        self._map_h = map_h
        self._map_slot_capacity = _cinky_map_table_capacity(map_w, map_h)

        self._ext = load(
            name=f"dinky_cuda_{_sources_hash()}",
            sources=[str(CUDA_DIR / "dinky_cuda.cu")],
            extra_include_paths=[str(CUDA_DIR)],
            extra_cuda_cflags=["-O3", "--use_fast_math"],
            verbose=False,
        )

        # Build ID maps from PolicyEnvInterface
        feat = {f.name: f.id for f in policy_env_info.obs_features}
        act = {name: idx for idx, name in enumerate(policy_env_info.all_action_names)}
        tag = {name: idx for idx, name in enumerate(policy_env_info.tags)}

        obs_half_w = policy_env_info.obs_width // 2
        obs_half_h = policy_env_info.obs_height // 2
        num_tokens = policy_env_info.observation_shape[0]
        token_dim = policy_env_info.observation_shape[1]

        # Inventory token base from first inv:* feature
        inv_token_base = 0
        for f in policy_env_info.obs_features:
            if f.name.startswith("inv:") and ":p" not in f.name:
                inv_token_base = int(f.normalization)
                break

        self._ext.set_config(
            # Actions
            _get_act(act, "noop"),
            _get_act(act, "move_north"),
            _get_act(act, "move_south"),
            _get_act(act, "move_west"),
            _get_act(act, "move_east"),
            # Feature IDs — self
            _get_feat(feat, "tag"),
            _get_feat(feat, "agent:group"),
            _get_feat(feat, "vibe"),
            _get_feat(feat, "last_action"),
            _get_feat(feat, "inv:energy"),
            _get_feat(feat, "inv:energy:p1"),
            _get_feat(feat, "inv:hp"),
            _get_feat(feat, "inv:hp:p1"),
            _get_feat(feat, "inv:carbon"),
            _get_feat(feat, "inv:carbon:p1"),
            _get_feat(feat, "inv:oxygen"),
            _get_feat(feat, "inv:oxygen:p1"),
            _get_feat(feat, "inv:germanium"),
            _get_feat(feat, "inv:germanium:p1"),
            _get_feat(feat, "inv:silicon"),
            _get_feat(feat, "inv:silicon:p1"),
            _get_feat(feat, "inv:heart"),
            _get_feat(feat, "inv:heart:p1"),
            _get_feat(feat, "inv:influence"),
            _get_feat(feat, "inv:influence:p1"),
            _get_feat(feat, "inv:aligner"),
            _get_feat(feat, "inv:aligner:p1"),
            _get_feat(feat, "inv:scrambler"),
            _get_feat(feat, "inv:scrambler:p1"),
            _get_feat(feat, "inv:miner"),
            _get_feat(feat, "inv:miner:p1"),
            _get_feat(feat, "inv:scout"),
            _get_feat(feat, "inv:scout:p1"),
            # Team inventory
            _get_feat(feat, "team:carbon"),
            _get_feat(feat, "team:carbon:p1"),
            _get_feat(feat, "team:oxygen"),
            _get_feat(feat, "team:oxygen:p1"),
            _get_feat(feat, "team:germanium"),
            _get_feat(feat, "team:germanium:p1"),
            _get_feat(feat, "team:silicon"),
            _get_feat(feat, "team:silicon:p1"),
            # Cell features
            _get_feat(feat, "remaining_uses"),
            _get_feat(feat, "territory:here"),
            _get_feat(feat, "territory:north"),
            _get_feat(feat, "territory:south"),
            _get_feat(feat, "territory:west"),
            _get_feat(feat, "territory:east"),
            _get_feat(feat, "clipped"),
            _get_feat(feat, "collective"),
            # Position
            _get_feat(feat, "lp:east"),
            _get_feat(feat, "lp:west"),
            _get_feat(feat, "lp:north"),
            _get_feat(feat, "lp:south"),
            # Tags
            _get_tag(tag, "agent"),
            _get_tag(tag, "wall"),
            _get_tag(tag, "hub"),
            _get_tag(tag, "junction"),
            _get_tag(tag, "ship"),
            _get_tag(tag, "carbon_extractor"),
            _get_tag(tag, "oxygen_extractor"),
            _get_tag(tag, "germanium_extractor"),
            _get_tag(tag, "silicon_extractor"),
            _get_tag(tag, "aligner"),
            _get_tag(tag, "scrambler"),
            _get_tag(tag, "miner"),
            _get_tag(tag, "scout"),
            tag.get("team:cogs", -2),
            tag.get("team:clips", -2),
            # Obs dims
            obs_half_w,
            obs_half_h,
            num_tokens,
            token_dim,
            inv_token_base,
        )

        self._num_tokens = policy_env_info.observation_shape[0]
        self._token_dim = policy_env_info.observation_shape[1]
        self._states: torch.Tensor | None = None
        self._map: torch.Tensor | None = None
        self._seen: torch.Tensor | None = None
        self._map_slots: torch.Tensor | None = None
        self._map_insert_serial: torch.Tensor | None = None
        self._map_cell_for_serial: torch.Tensor | None = None
        self._map_slot_to_cell: torch.Tensor | None = None
        self._astar_gscore: torch.Tensor | None = None
        self._astar_meta: torch.Tensor | None = None
        self._astar_heap: torch.Tensor | None = None
        self._astar_touched: torch.Tensor | None = None
        self._bfs_queue: torch.Tensor | None = None
        self._num_agents: int | None = None

    def _cuda_step(
        self,
        observations: torch.Tensor,
        actions: torch.Tensor,
        dones: torch.Tensor | None = None,
    ) -> None:
        N = observations.shape[0]

        if self._states is None or self._num_agents != N:
            self._num_agents = N
            map_w = self._map_w
            map_h = self._map_h
            seen_stride = (map_h * map_w + 31) // 32
            # DinkyCellCompact = 4 bytes: tag (int8) + flags (uint8) + territory label (int8) + jflags (uint8)
            self._map = torch.zeros(
                N * map_h * map_w * 4,
                dtype=torch.uint8,
                device=self.device,
            )
            self._seen = torch.zeros(
                N * seen_stride,
                dtype=torch.int32,
                device=self.device,
            )
            self._map_slots = torch.full(
                (N * map_h * map_w,),
                fill_value=-1,
                dtype=torch.int32,
                device=self.device,
            )
            self._map_insert_serial = torch.full(
                (N * map_h * map_w,),
                fill_value=-1,
                dtype=torch.int32,
                device=self.device,
            )
            self._map_cell_for_serial = torch.full(
                (N * map_h * map_w,),
                fill_value=-1,
                dtype=torch.int32,
                device=self.device,
            )
            self._map_slot_to_cell = torch.full(
                (N * self._map_slot_capacity,),
                fill_value=-1,
                dtype=torch.int32,
                device=self.device,
            )
            self._astar_gscore = torch.full(
                (N * map_h * map_w,),
                fill_value=torch.iinfo(torch.int16).max,
                dtype=torch.int16,
                device=self.device,
            )
            self._astar_meta = torch.full(
                (N * map_h * map_w,),
                fill_value=255,
                dtype=torch.uint8,
                device=self.device,
            )
            self._astar_heap = torch.empty(
                (N * _DINKY_ASTAR_MAX_EXPAND * _DINKY_HEAP_ENTRY_BYTES,),
                dtype=torch.uint8,
                device=self.device,
            )
            self._astar_touched = torch.empty(
                (N * _DINKY_ASTAR_MAX_EXPAND * 2,),
                dtype=torch.uint8,
                device=self.device,
            )
            self._bfs_queue = torch.empty(
                (N * (_DINKY_BFS_MAX + 1) * 2,),
                dtype=torch.uint8,
                device=self.device,
            )
            self._states = self._ext.init_states(
                N,
                self.device,
                map_w,
                map_h,
                self._map_slot_capacity,
                self._map,
                self._seen,
                self._map_slots,
                self._map_insert_serial,
                self._map_cell_for_serial,
                self._map_slot_to_cell,
                self._astar_gscore,
                self._astar_meta,
            )

        self._ext.teacher_step(
            observations,
            actions,
            self._states,
            dones,
            self._map_w,
            self._map_h,
            self._map_slot_capacity,
            self._map,
            self._seen,
            self._map_slots,
            self._map_insert_serial,
            self._map_cell_for_serial,
            self._map_slot_to_cell,
            self._astar_gscore,
            self._astar_meta,
            self._astar_heap,
            self._astar_touched,
            self._bfs_queue,
        )

    # ------------------------------------------------------------------
    # MultiAgentPolicy interface
    # ------------------------------------------------------------------

    def agent_policy(self, agent_id: int) -> AgentPolicy:
        return _CudaDinkyAgentPolicy(self, agent_id)

    def step_batch(self, raw_observations, raw_actions, dones=None) -> None:
        obs_t = torch.as_tensor(raw_observations, dtype=torch.uint8, device=self.device)
        actions_t = torch.zeros(obs_t.shape[0], dtype=torch.int64, device=self.device)
        dones_t = torch.as_tensor(dones, dtype=torch.bool, device=self.device) if dones is not None else None
        self._cuda_step(obs_t, actions_t, dones_t)
        if isinstance(raw_actions, np.ndarray):
            raw_actions[:] = actions_t.cpu().numpy()
        else:
            raw_actions.copy_(actions_t)

    def step_single(self, agent_id: int, obs: AgentObservation) -> int:
        obs_t = torch.full((1, self._num_tokens, self._token_dim), 255, dtype=torch.uint8, device=self.device)
        for idx, token in enumerate(obs.tokens):
            if idx >= self._num_tokens:
                break
            obs_t[0, idx, : len(token.raw_token)] = torch.tensor(token.raw_token, dtype=torch.uint8)
        actions_t = torch.zeros(1, dtype=torch.int64, device=self.device)
        self._cuda_step(obs_t, actions_t)
        return int(actions_t[0])


class _CudaDinkyAgentPolicy(AgentPolicy):
    def __init__(self, parent: CudaDinkyPolicy, agent_id: int):
        super().__init__(parent.policy_env_info)
        self._parent = parent
        self._agent_id = agent_id

    def step(self, obs: AgentObservation) -> Action:
        action_index = self._parent.step_single(self._agent_id, obs)
        action_names = self.policy_env_info.all_action_names
        if action_index < len(action_names):
            return Action(name=action_names[action_index])
        return Action(name=action_names[0])

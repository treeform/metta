"""CUDA implementation of the planky scripted teacher agent."""

from __future__ import annotations

import hashlib
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import torch
from torch.utils.cpp_extension import load

from metta.rl.training.cuda_teacher import register_cuda_teacher
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

CUDA_DIR = Path(__file__).parent


def _sources_hash() -> str:
    """Hash all CUDA source files to detect changes."""
    h = hashlib.md5()
    for pattern in ("*.cu", "kernels/*.cuh"):
        for f in sorted(CUDA_DIR.glob(pattern)):
            h.update(f.read_bytes())
    return h.hexdigest()[:8]


def _get_feat(feat: dict, key: str) -> int:
    return feat.get(key, -1)


def _get_tag(tag: dict, key: str) -> int:
    for variant in (key, f"type:{key}", f"type:c:{key}"):
        if variant in tag:
            return tag[variant]
    return -2


def _get_act(act: dict, key: str, fallback: str | None = None, default: int = 0) -> int:
    if key in act:
        return act[key]
    if fallback and fallback in act:
        return act[fallback]
    return default


def _build_id_maps(pei: PolicyEnvInterface) -> dict:
    """Extract action/feature/tag/vibe IDs from PolicyEnvInterface."""
    feat = {f.name: f.id for f in pei.obs_features}
    act = {name: idx for idx, name in enumerate(pei.all_action_names)}
    tag = {name: idx for idx, name in enumerate(pei.tags)}

    # Vibe IDs: derived from change_vibe_* actions in order
    vibe_names: list[str] = []
    for name in pei.all_action_names:
        if name.startswith("change_vibe_"):
            vibe_names.append(name[len("change_vibe_") :])
    vibe = {name: idx for idx, name in enumerate(vibe_names)}

    # Inventory token base: normalization of first inv:* feature
    inv_token_base = 0
    for f in pei.obs_features:
        if f.name.startswith("inv:") and ":p" not in f.name:
            inv_token_base = int(f.normalization)
            break

    return {
        "feat": feat,
        "act": act,
        "tag": tag,
        "vibe": vibe,
        "vibe_names": vibe_names,
        "inv_token_base": inv_token_base,
    }


def _parse_planky_config(policy_uri: str) -> dict:
    """Parse planky-specific config from policy URI query params."""
    parsed = urlparse(policy_uri)
    params = parse_qs(parsed.query)

    def get_int(key: str, default: int) -> int:
        vals = params.get(key)
        if vals:
            return int(vals[0])
        return default

    return {
        "miner": get_int("miner", -1),
        "scout": get_int("scout", 0),
        "aligner": get_int("aligner", -1),
        "scrambler": get_int("scrambler", -1),
        "stem": get_int("stem", 0),
        "disable_role_switching": get_int("disable_role_switching", 0),
    }


# Role constants (must match CUDA)
ROLE_MINER = 0
ROLE_SCOUT = 1
ROLE_ALIGNER = 2
ROLE_SCRAMBLER = 3
ROLE_STEM = 4


def _compute_roles(num_agents: int, config: dict) -> tuple[list[int], int]:
    """Compute role assignments matching Nim planky_policy defaults."""
    miner = config["miner"]
    scout = config["scout"]
    aligner = config["aligner"]
    scrambler = config["scrambler"]
    stem = config["stem"]
    disable_switching = config["disable_role_switching"]

    any_explicit = (miner >= 0) or (aligner >= 0) or (scrambler >= 0) or (scout > 0)
    if stem > 0 or any_explicit:
        if miner == -1:
            miner = 0
        if aligner == -1:
            aligner = 0
        if scrambler == -1:
            scrambler = 0
    else:
        miner = 4
        aligner = 4
        scrambler = 0

    team: list[int] = []
    team.extend([ROLE_MINER] * miner)
    team.extend([ROLE_SCOUT] * scout)
    team.extend([ROLE_ALIGNER] * aligner)
    team.extend([ROLE_SCRAMBLER] * scrambler)
    team.extend([ROLE_STEM] * stem)
    if not team:
        team.append(ROLE_MINER)

    roles = []
    while len(roles) < num_agents:
        for r in team:
            if len(roles) >= num_agents:
                break
            roles.append(r)

    # First aligner converts to scrambler at step 1000
    convert_scrambler_id = -1
    if not disable_switching:
        for i, r in enumerate(roles):
            if r == ROLE_ALIGNER:
                convert_scrambler_id = i
                break

    return roles, convert_scrambler_id


@register_cuda_teacher("planky")
class CudaPlankyPolicy:
    def __init__(
        self,
        policy_env_info: PolicyEnvInterface,
        device: torch.device,
        policy_uri: str = "",
        map_w: int = 128,
        map_h: int = 128,
    ):
        self.device = device

        if policy_uri:
            qs = parse_qs(urlparse(policy_uri).query)
            if "map_w" in qs:
                map_w = int(qs["map_w"][0])
            if "map_h" in qs:
                map_h = int(qs["map_h"][0])

        self._ext = load(
            name=f"planky_cuda_{_sources_hash()}",
            sources=[str(CUDA_DIR / "planky_cuda.cu")],
            extra_include_paths=[str(CUDA_DIR)],
            extra_cuda_cflags=["-O3", "--use_fast_math"],
            verbose=False,
        )

        ids = _build_id_maps(policy_env_info)
        feat = ids["feat"]
        act = ids["act"]
        tag = ids["tag"]
        vibe = ids["vibe"]

        obs_half_w = policy_env_info.obs_width // 2
        obs_half_h = policy_env_info.obs_height // 2
        num_tokens = policy_env_info.observation_shape[0]
        token_dim = policy_env_info.observation_shape[1]

        self._ext.set_config(
            # Action IDs
            _get_act(act, "noop"),
            _get_act(act, "move_north"),
            _get_act(act, "move_south"),
            _get_act(act, "move_west"),
            _get_act(act, "move_east"),
            _get_act(act, "change_vibe_miner"),
            _get_act(act, "change_vibe_scout"),
            _get_act(act, "change_vibe_aligner"),
            _get_act(act, "change_vibe_scrambler"),
            # Feature IDs — self
            _get_feat(feat, "tag"),
            _get_feat(feat, "agent:group"),
            _get_feat(feat, "vibe"),
            _get_feat(feat, "last_action"),
            _get_feat(feat, "inv:energy"),
            _get_feat(feat, "inv:hp"),
            _get_feat(feat, "inv:carbon"),
            _get_feat(feat, "inv:oxygen"),
            _get_feat(feat, "inv:germanium"),
            _get_feat(feat, "inv:silicon"),
            _get_feat(feat, "inv:heart"),
            _get_feat(feat, "inv:influence"),
            _get_feat(feat, "inv:miner"),
            _get_feat(feat, "inv:scout"),
            _get_feat(feat, "inv:aligner"),
            _get_feat(feat, "inv:scrambler"),
            # Power features
            _get_feat(feat, "inv:carbon:p1"),
            _get_feat(feat, "inv:carbon:p2"),
            _get_feat(feat, "inv:oxygen:p1"),
            _get_feat(feat, "inv:oxygen:p2"),
            _get_feat(feat, "inv:germanium:p1"),
            _get_feat(feat, "inv:germanium:p2"),
            _get_feat(feat, "inv:silicon:p1"),
            _get_feat(feat, "inv:silicon:p2"),
            _get_feat(feat, "inv:heart:p1"),
            _get_feat(feat, "inv:heart:p2"),
            _get_feat(feat, "inv:hp:p1"),
            _get_feat(feat, "inv:hp:p2"),
            # Team inventory (hub-based)
            _get_feat(feat, "team:carbon"),
            _get_feat(feat, "team:oxygen"),
            _get_feat(feat, "team:germanium"),
            _get_feat(feat, "team:silicon"),
            _get_feat(feat, "team:heart"),
            _get_feat(feat, "team:influence"),
            _get_feat(feat, "team:carbon:p1"),
            _get_feat(feat, "team:carbon:p2"),
            _get_feat(feat, "team:oxygen:p1"),
            _get_feat(feat, "team:oxygen:p2"),
            _get_feat(feat, "team:germanium:p1"),
            _get_feat(feat, "team:germanium:p2"),
            _get_feat(feat, "team:silicon:p1"),
            _get_feat(feat, "team:silicon:p2"),
            _get_feat(feat, "team:heart:p1"),
            _get_feat(feat, "team:heart:p2"),
            _get_feat(feat, "team:influence:p1"),
            _get_feat(feat, "team:influence:p2"),
            # Entity
            _get_feat(feat, "remaining_uses"),
            _get_feat(feat, "territory:here"),
            _get_feat(feat, "territory:north"),
            _get_feat(feat, "territory:south"),
            _get_feat(feat, "territory:west"),
            _get_feat(feat, "territory:east"),
            _get_feat(feat, "clipped"),
            # Position
            _get_feat(feat, "lp:east"),
            _get_feat(feat, "lp:west"),
            _get_feat(feat, "lp:north"),
            _get_feat(feat, "lp:south"),
            # Tags
            _get_tag(tag, "agent"),
            _get_tag(tag, "wall"),
            _get_tag(tag, "hub"),
            _get_tag(tag, "chest"),
            _get_tag(tag, "junction"),
            _get_tag(tag, "carbon_extractor"),
            _get_tag(tag, "oxygen_extractor"),
            _get_tag(tag, "germanium_extractor"),
            _get_tag(tag, "silicon_extractor"),
            _get_tag(tag, "miner"),
            _get_tag(tag, "scout"),
            _get_tag(tag, "aligner"),
            _get_tag(tag, "scrambler"),
            # Alignment tags (team:cogs/team:clips on multi-tag entities)
            tag.get("team:cogs", -2),
            tag.get("team:clips", -2),
            # Vibes
            vibe.get("miner", -1),
            vibe.get("scout", -1),
            vibe.get("aligner", -1),
            vibe.get("scrambler", -1),
            vibe.get("default", 0),
            vibe.get("gear", -1),
            # Obs dims
            obs_half_w,
            obs_half_h,
            num_tokens,
            token_dim,
            ids["inv_token_base"],
        )

        self._num_agents: int = policy_env_info.num_agents
        self._map_w = map_w
        self._map_h = map_h
        self._states: torch.Tensor | None = None
        self._astar_g: torch.Tensor | None = None
        self._astar_from: torch.Tensor | None = None
        self._map: torch.Tensor | None = None
        self._seen: torch.Tensor | None = None
        self._roles_set = False

        # Pre-compute role assignments
        self._planky_config = _parse_planky_config(policy_uri)
        self._roles, self._convert_scrambler_id = _compute_roles(self._num_agents, self._planky_config)

    def _ensure_roles(self) -> None:
        if self._roles_set:
            return
        roles_tensor = torch.tensor(self._roles, dtype=torch.int8)
        self._ext.set_roles(roles_tensor, self._convert_scrambler_id)
        self._roles_set = True

    def _cuda_step(
        self,
        observations: torch.Tensor,
        actions: torch.Tensor,
        dones: torch.Tensor | None = None,
    ) -> None:
        N = observations.shape[0]

        if self._states is None or self._num_agents != N:
            self._num_agents = N
            self._roles, self._convert_scrambler_id = _compute_roles(N, self._planky_config)
            self._roles_set = False
            self._states = None
            self._astar_g = None
            self._astar_from = None
            self._map = None
            self._seen = None

        self._ensure_roles()

        if self._states is None:
            # Release cached (unused) GPU memory before large contiguous allocations
            # to avoid fragmentation-induced OOM after other runs in the same process.
            if self.device.type == "cuda":
                torch.cuda.empty_cache()
            map_w = self._map_w
            map_h = self._map_h
            seen_stride = (map_h * map_w + 31) // 32
            # CellCompact = 2 bytes (int8_t tag + uint8_t flags): use uint8 x2
            self._map = torch.zeros(
                N * map_h * map_w * 2,
                dtype=torch.uint8,
                device=self.device,
            )
            self._seen = torch.zeros(
                N * seen_stride,
                dtype=torch.int32,
                device=self.device,
            )
            self._states = self._ext.init_states(N, self.device, map_w, map_h, self._map, self._seen)
            # 0x7FFF (INT16_MAX) is the "unvisited" sentinel for A*.
            # Must be initialized so the first A* call sees a clean slate.
            # astar_from is read-before-write only on visited cells (g != 0x7FFF),
            # so it does not need initialization.
            self._astar_g = torch.full(
                (N * map_h * map_w,),
                0x7FFF,
                dtype=torch.int16,
                device=self.device,
            )
            self._astar_from = torch.empty(
                N * map_h * map_w * 2,
                dtype=torch.int16,
                device=self.device,
            )

        self._ext.teacher_step(
            observations,
            actions,
            self._states,
            dones,
            self._map_w,
            self._map_h,
            self._astar_g,
            self._astar_from,
            self._map,
            self._seen,
        )

    def step_batch(self, raw_observations, raw_actions, dones=None) -> None:
        obs_t = torch.as_tensor(raw_observations, dtype=torch.uint8, device=self.device)
        actions_t = torch.zeros(obs_t.shape[0], dtype=torch.int64, device=self.device)
        dones_t = torch.as_tensor(dones, dtype=torch.bool, device=self.device) if dones is not None else None
        self._cuda_step(obs_t, actions_t, dones_t)
        if isinstance(raw_actions, np.ndarray):
            raw_actions[:] = actions_t.cpu().numpy()
        else:
            raw_actions.copy_(actions_t)

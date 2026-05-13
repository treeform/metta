"""Smoke tests for the CUDA dinky teacher.

Unlike thinky/planky, there is no Nim dinky supervisor in this repo to compare
against (dinky is an external agent). These tests verify:
  - The CUDA extension compiles and loads.
  - Actions are produced (not all noops).
  - No crashes over extended gameplay with episode resets.
  - Action distribution is sane (only move + noop, no out-of-range).

Requires a CUDA GPU (JIT-compiled on first use).
"""

import ctypes
import importlib.util
from pathlib import Path

import numpy as np
import pytest
import torch

from cogames.cli.mission import get_mission
from mettagrid.envs.mettagrid_puffer_env import MettaGridPufferEnv
from mettagrid.policy.policy import PolicySpec
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.simulator import Simulator
from tests.rl.cuda_teacher_harness import make_teacher_env


def _has_external_cogames_agents_policy() -> bool:
    spec = importlib.util.find_spec("cogames_agents")
    if spec is None or spec.origin is None:
        return False
    if Path(spec.origin).resolve() == Path.cwd().resolve() / "cogames_agents" / "__init__.py":
        return False
    return importlib.util.find_spec("cogames_agents.policy") is not None


pytestmark = [
    pytest.mark.skipif(not torch.cuda.is_available(), reason="CUDA not available"),
    pytest.mark.skipif(
        not _has_external_cogames_agents_policy(),
        reason="cogames_agents is an optional external policy package",
    ),
]

_SUPERVISOR_SPEC = PolicySpec(class_path="cogames_agents.policy.nim_agents.agents.NlankyAgentsMultiPolicy")


def _cuda_dinky_factory(policy_env_info, device):
    from metta.rl.training.cuda_teacher.cuda_dinky_policy import CudaDinkyPolicy  # noqa: PLC0415

    return CudaDinkyPolicy(policy_env_info, device)


class _DinkySpecialCell(ctypes.Structure):
    _fields_ = [("mx", ctypes.c_int16), ("my", ctypes.c_int16), ("remaining_uses", ctypes.c_int8)]


class _DinkyAgentState(ctypes.Structure):
    _fields_ = [
        ("pos_x", ctypes.c_int16),
        ("pos_y", ctypes.c_int16),
        ("map_w", ctypes.c_int32),
        ("map_h", ctypes.c_int32),
        ("map", ctypes.c_void_p),
        ("seen", ctypes.c_void_p),
        ("map_slots", ctypes.c_void_p),
        ("map_insert_serial", ctypes.c_void_p),
        ("map_cell_for_serial", ctypes.c_void_p),
        ("map_slot_to_cell", ctypes.c_void_p),
        ("map_entry_count", ctypes.c_int32),
        ("map_table_mask", ctypes.c_int32),
        ("map_slot_capacity", ctypes.c_int32),
        ("specials", _DinkySpecialCell * 32),
        ("num_specials", ctypes.c_int8),
        ("step", ctypes.c_int32),
        ("preferred_rig", ctypes.c_int8),
        ("last_rig_change_step", ctypes.c_int32),
        ("seen_hub", ctypes.c_uint8),
        ("hub_mx", ctypes.c_int16),
        ("hub_my", ctypes.c_int16),
        ("key_locs", (ctypes.c_int16 * 2) * 8),
        ("num_key_locs", ctypes.c_int8),
        ("ship_locs", (ctypes.c_int16 * 2) * 4),
        ("ship_idx", ctypes.c_int8),
        ("troubled", ((ctypes.c_int16 * 2) * 4096)),
        ("troubled_head", ctypes.c_int16),
        ("troubled_count", ctypes.c_int16),
        ("last_actions", ctypes.c_int8 * 8),
        ("num_last_actions", ctypes.c_int8),
        ("need_heal", ctypes.c_uint8),
        ("first_step", ctypes.c_uint8),
        ("rng_a0", ctypes.c_uint64),
        ("rng_a1", ctypes.c_uint64),
        ("path_head", ctypes.c_int16),
        ("path_len", ctypes.c_int16),
        ("path", ctypes.c_uint16 * 3584),
    ]


def _run_dinky_smoke(mission: str, cogs: int, num_steps: int, step_with: str = "noop", seed: int = 42):
    """Run CUDA dinky and return action stats."""
    device = torch.device("cuda:0")
    env, env_cfg, policy_env_info = make_teacher_env(
        mission, cogs, max_steps=num_steps + 10, supervisor_spec=_SUPERVISOR_SPEC, seed=seed
    )
    cuda_teacher = _cuda_dinky_factory(policy_env_info, device)

    num_agents = env_cfg.game.num_agents
    action_names = list(policy_env_info.all_action_names)
    noop_idx = action_names.index("noop")
    move_names = {"move_north", "move_south", "move_east", "move_west"}

    action_counts: dict[str, int] = {}
    out_of_range = 0

    for _step_i in range(num_steps):
        obs = env.observations
        nim_actions = env.teacher_actions.copy()

        obs_gpu = torch.as_tensor(np.ascontiguousarray(obs), dtype=torch.uint8, device=device)
        actions_gpu = torch.zeros(num_agents, dtype=torch.int64, device=device)
        dones_gpu = torch.zeros(num_agents, dtype=torch.bool, device=device)
        cuda_teacher.step_batch(obs_gpu, actions_gpu, dones_gpu)
        actions = actions_gpu.cpu().numpy()

        for a in actions:
            if a < 0 or a >= len(action_names):
                out_of_range += 1
            else:
                name = action_names[a]
                action_counts[name] = action_counts.get(name, 0) + 1

        if step_with == "nim":
            env.step(nim_actions)
        else:
            env.step(np.full(num_agents, noop_idx, dtype=np.int32))

    env.close()

    total = sum(action_counts.values())
    move_count = sum(action_counts.get(m, 0) for m in move_names)
    noop_count = action_counts.get("noop", 0)

    print(f"\n=== dinky smoke: {mission} (cogs={cogs}, steps={num_steps}, step_with={step_with}) ===")
    print(f"Total: {total}, Moves: {move_count} ({100 * move_count / total:.1f}%), Noops: {noop_count}")
    if out_of_range:
        print(f"OUT OF RANGE: {out_of_range}")
    for name, count in sorted(action_counts.items(), key=lambda x: -x[1]):
        if 100 * count / total > 1.0:
            print(f"  {name}: {count} ({100 * count / total:.1f}%)")

    return total, move_count, noop_count, out_of_range, action_counts


def _collect_cuda_actions(
    mission: str,
    cogs: int,
    num_steps: int,
    *,
    seed: int = 42,
    step_with: str = "noop",
) -> list[list[int]]:
    device = torch.device("cuda:0")
    _, env_cfg, _ = get_mission(mission, variants_arg=None, cogs=cogs)
    env_cfg.game.max_steps = num_steps + 10
    env = MettaGridPufferEnv(Simulator(), env_cfg, supervisor_policy_spec=None)
    env.reset(seed=seed)
    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    cuda_teacher = _cuda_dinky_factory(policy_env_info, device)

    num_agents = env_cfg.game.num_agents
    action_names = list(policy_env_info.all_action_names)
    noop_idx = action_names.index("noop")
    actions_by_step: list[list[int]] = []

    for _step_i in range(num_steps):
        obs_gpu = torch.as_tensor(np.ascontiguousarray(env.observations), dtype=torch.uint8, device=device)
        actions_gpu = torch.zeros(num_agents, dtype=torch.int64, device=device)
        cuda_teacher.step_batch(obs_gpu, actions_gpu)
        actions = actions_gpu.cpu().numpy().astype(np.int32)
        actions_by_step.append(actions.tolist())

        if step_with == "nim":
            raise ValueError("raw-env action collection does not support step_with='nim'")
        else:
            env.step(np.full(num_agents, noop_idx, dtype=np.int32))

    env.close()
    return actions_by_step


def test_cuda_dinky_compiles():
    """CUDA extension compiles and dinky teacher can be instantiated."""
    device = torch.device("cuda:0")
    env, _, policy_env_info = make_teacher_env("machina_1", cogs=2, max_steps=10, supervisor_spec=_SUPERVISOR_SPEC)
    teacher = _cuda_dinky_factory(policy_env_info, device)
    assert teacher is not None
    env.close()


def test_cuda_dinky_actions_sane():
    """Dinky only produces move and noop actions, no out-of-range."""
    total, move_count, noop_count, out_of_range, action_counts = _run_dinky_smoke("machina_1", cogs=8, num_steps=200)
    assert out_of_range == 0, f"{out_of_range} out-of-range actions"
    assert move_count + noop_count == total, f"Non-move/noop actions: {action_counts}"
    assert move_count > total * 0.8, f"Too few moves: {move_count}/{total}"


def test_cuda_dinky_gameplay_long():
    """No crashes over 1000 gameplay steps with Nim-driven env."""
    total, move_count, noop_count, out_of_range, _ = _run_dinky_smoke(
        "machina_1", cogs=8, num_steps=1000, step_with="nim"
    )
    assert out_of_range == 0
    assert move_count > total * 0.5, f"Too few moves in gameplay: {move_count}/{total}"


def test_cuda_dinky_directional_diversity():
    """All four move directions are used when agents actually traverse the map."""
    _, _, _, _, action_counts = _run_dinky_smoke("machina_1", cogs=8, num_steps=500, step_with="nim")
    for d in ["move_north", "move_south", "move_east", "move_west"]:
        assert action_counts.get(d, 0) > 0, f"Direction {d} never used"


def test_cuda_dinky_marks_visible_hub_cells_as_populated() -> None:
    device = torch.device("cuda:0")
    env, env_cfg, policy_env_info = make_teacher_env(
        "machina_1",
        cogs=8,
        max_steps=20,
        supervisor_spec=_SUPERVISOR_SPEC,
        seed=42,
    )
    cuda_teacher = _cuda_dinky_factory(policy_env_info, device)

    actions = torch.zeros(env_cfg.game.num_agents, dtype=torch.int64, device=device)
    dones = torch.zeros(env_cfg.game.num_agents, dtype=torch.bool, device=device)
    obs_gpu = torch.as_tensor(np.ascontiguousarray(env.observations), dtype=torch.uint8, device=device)
    cuda_teacher.step_batch(obs_gpu, actions, dones)

    assert cuda_teacher._states is not None
    assert cuda_teacher._map is not None

    state_bytes = cuda_teacher._states.detach().cpu().numpy().tobytes()
    map_bytes = (
        cuda_teacher._map.detach()
        .cpu()
        .numpy()
        .reshape(
            env_cfg.game.num_agents,
            cuda_teacher._map_h,
            cuda_teacher._map_w,
            4,
        )
    )
    hub_tag = policy_env_info.tags.index("type:hub")

    total_visible_hub_cells = 0
    for agent_id in range(env_cfg.game.num_agents):
        state = _DinkyAgentState.from_buffer_copy(
            state_bytes[agent_id * ctypes.sizeof(_DinkyAgentState) : (agent_id + 1) * ctypes.sizeof(_DinkyAgentState)]
        )
        agent_map = map_bytes[agent_id]
        hub_mask = agent_map[:, :, 0] == hub_tag
        if not np.any(hub_mask):
            continue
        total_visible_hub_cells += int(hub_mask.sum())
        hub_flags = agent_map[:, :, 1][hub_mask]
        assert np.all(hub_flags & 1), (
            f"agent {agent_id} has hub cells without has_data bit set: "
            f"{hub_flags.tolist()} at pos {(state.pos_x, state.pos_y)}"
        )

    env.close()
    assert total_visible_hub_cells > 0


def test_cuda_dinky_global_tokens_do_not_mark_origin_visible() -> None:
    device = torch.device("cuda:0")
    _, env_cfg, _ = get_mission("machina_1", variants_arg=None, cogs=1)
    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    cuda_teacher = _cuda_dinky_factory(policy_env_info, device)
    feat_ids = {feature.name: feature.id for feature in policy_env_info.obs_features}

    obs = np.full(policy_env_info.observation_shape, 255, dtype=np.uint8)
    obs[0] = [0xFE, feat_ids["team:carbon"], 7]
    batch_obs = obs[None, ...]
    actions = np.zeros(1, dtype=np.int32)
    cuda_teacher.step_batch(batch_obs, actions)

    assert cuda_teacher._map is not None
    assert cuda_teacher._seen is not None

    map_bytes = cuda_teacher._map.detach().cpu().numpy().reshape(1, cuda_teacher._map_h, cuda_teacher._map_w, 4)
    center_y = cuda_teacher._map_h // 2
    center_x = cuda_teacher._map_w // 2

    assert int(map_bytes[0, center_y, center_x, 0]) == 255
    assert int(map_bytes[0, center_y, center_x, 1]) == 1
    assert int(map_bytes[0, center_y, center_x, 2]) == 255
    assert int(map_bytes[0, center_y, center_x, 3]) == 0


def test_cuda_dinky_opening_actions_are_deterministic_for_seed42() -> None:
    first = _collect_cuda_actions("machina_1", cogs=8, num_steps=12, seed=42)
    second = _collect_cuda_actions("machina_1", cogs=8, num_steps=12, seed=42)
    assert first == second


def test_cuda_dinky_enemy_junction_prefers_visible_target() -> None:
    device = torch.device("cuda:0")
    _, env_cfg, _ = get_mission("machina_1", variants_arg=None, cogs=1)
    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    cuda_teacher = _cuda_dinky_factory(policy_env_info, device)

    init_obs = np.full(policy_env_info.observation_shape, 255, dtype=np.uint8)
    init_batch_obs = init_obs[None, ...]
    init_actions = np.zeros(1, dtype=np.int32)
    cuda_teacher.step_batch(init_batch_obs, init_actions)

    assert cuda_teacher._states is not None
    assert cuda_teacher._map is not None

    state_size = ctypes.sizeof(_DinkyAgentState)
    state = _DinkyAgentState.from_buffer_copy(cuda_teacher._states.detach().cpu().numpy().tobytes()[:state_size])
    state.step = 100
    state.pos_x = 0
    state.pos_y = 0
    state.seen_hub = 1
    state.first_step = 0
    state.need_heal = 0
    state.path_head = 0
    state.path_len = 0
    state.num_last_actions = 0

    state_bytes = cuda_teacher._states.detach().cpu().numpy().copy()
    state_bytes[:state_size] = np.frombuffer(bytes(state), dtype=np.uint8)
    cuda_teacher._states.copy_(torch.as_tensor(state_bytes, dtype=cuda_teacher._states.dtype, device=device))

    agent_map = cuda_teacher._map.detach().cpu().numpy().reshape(1, cuda_teacher._map_h, cuda_teacher._map_w, 4).copy()
    agent_map.fill(0)
    center_x = cuda_teacher._map_w // 2
    center_y = cuda_teacher._map_h // 2
    junction_tag = policy_env_info.tags.index("type:junction")
    agent_map[0, center_y, center_x - 6] = [junction_tag, 1, 0, 0x02]
    cuda_teacher._map.copy_(
        torch.as_tensor(
            agent_map.reshape(cuda_teacher._map.shape),
            dtype=cuda_teacher._map.dtype,
            device=device,
        )
    )

    feat_ids = {feature.name: feature.id for feature in policy_env_info.obs_features}
    tag_ids = {tag: i for i, tag in enumerate(policy_env_info.tags)}

    def pack_token(rel_x: int, rel_y: int, feat_id: int, value: int) -> list[int]:
        loc_packed = ((rel_y + policy_env_info.obs_height // 2) << 4) | (rel_x + policy_env_info.obs_width // 2)
        return [loc_packed, feat_id, value]

    obs = np.full(policy_env_info.observation_shape, 255, dtype=np.uint8)
    tokens = [
        pack_token(0, 0, feat_ids["tag"], tag_ids["team:cogs"]),
        pack_token(0, 0, feat_ids["tag"], tag_ids["type:agent"]),
        pack_token(0, 0, feat_ids["inv:scrambler"], 1),
        pack_token(0, 0, feat_ids["inv:heart"], 1),
        pack_token(0, 0, feat_ids["inv:hp"], 160),
        pack_token(0, 0, feat_ids["inv:energy"], 20),
        pack_token(1, 0, feat_ids["tag"], tag_ids["team:clips"]),
        pack_token(1, 0, feat_ids["tag"], tag_ids["type:junction"]),
    ]
    for i, token in enumerate(tokens):
        obs[i] = token

    batch_obs = obs[None, ...]
    actions = np.zeros(1, dtype=np.int32)
    cuda_teacher.step_batch(batch_obs, actions)

    action_names = list(policy_env_info.all_action_names)
    assert action_names[int(actions[0])] == "move_east"


def test_cuda_dinky_scrambler_keeps_ship_target_when_spawn_path_fails() -> None:
    device = torch.device("cuda:0")
    _, env_cfg, _ = get_mission("machina_1", variants_arg=None, cogs=1)
    policy_env_info = PolicyEnvInterface.from_mg_cfg(env_cfg)
    cuda_teacher = _cuda_dinky_factory(policy_env_info, device)

    init_obs = np.full(policy_env_info.observation_shape, 255, dtype=np.uint8)
    init_batch_obs = init_obs[None, ...]
    init_actions = np.zeros(1, dtype=np.int32)
    cuda_teacher.step_batch(init_batch_obs, init_actions)

    assert cuda_teacher._states is not None
    assert cuda_teacher._map is not None

    state_size = ctypes.sizeof(_DinkyAgentState)
    state = _DinkyAgentState.from_buffer_copy(cuda_teacher._states.detach().cpu().numpy().tobytes()[:state_size])
    state.step = 592
    state.pos_x = 0
    state.pos_y = 0
    state.seen_hub = 1
    state.first_step = 0
    state.need_heal = 0
    state.path_head = 0
    state.path_len = 0
    state.num_last_actions = 0
    state.ship_idx = 2

    center_x = cuda_teacher._map_w // 2
    center_y = cuda_teacher._map_h // 2
    ship_offsets = [(-40, -38), (-40, 38), (36, -38), (36, 38)]
    for i, (offset_x, offset_y) in enumerate(ship_offsets):
        state.ship_locs[i][0] = center_x + offset_x
        state.ship_locs[i][1] = center_y + offset_y

    state_bytes = cuda_teacher._states.detach().cpu().numpy().copy()
    state_bytes[:state_size] = np.frombuffer(bytes(state), dtype=np.uint8)
    cuda_teacher._states.copy_(torch.as_tensor(state_bytes, dtype=cuda_teacher._states.dtype, device=device))

    agent_map = cuda_teacher._map.detach().cpu().numpy().reshape(1, cuda_teacher._map_h, cuda_teacher._map_w, 4).copy()
    agent_map.fill(0)
    agent_map[0, center_y, center_x] = [255, 1, 255, 0]
    cuda_teacher._map.copy_(
        torch.as_tensor(
            agent_map.reshape(cuda_teacher._map.shape),
            dtype=cuda_teacher._map.dtype,
            device=device,
        )
    )

    feat_ids = {feature.name: feature.id for feature in policy_env_info.obs_features}
    tag_ids = {tag: i for i, tag in enumerate(policy_env_info.tags)}

    def pack_token(rel_x: int, rel_y: int, feat_id: int, value: int) -> list[int]:
        loc_packed = ((rel_y + policy_env_info.obs_height // 2) << 4) | (rel_x + policy_env_info.obs_width // 2)
        return [loc_packed, feat_id, value]

    obs = np.full(policy_env_info.observation_shape, 255, dtype=np.uint8)
    tokens = [
        pack_token(0, 0, feat_ids["tag"], tag_ids["team:cogs"]),
        pack_token(0, 0, feat_ids["tag"], tag_ids["type:agent"]),
        pack_token(0, 0, feat_ids["inv:scrambler"], 1),
        pack_token(0, 0, feat_ids["inv:heart"], 1),
        pack_token(0, 0, feat_ids["inv:hp"], 160),
        pack_token(0, 0, feat_ids["inv:energy"], 20),
    ]
    for i, token in enumerate(tokens):
        obs[i] = token

    batch_obs = obs[None, ...]
    actions = np.zeros(1, dtype=np.int32)
    cuda_teacher.step_batch(batch_obs, actions)

    state_after = _DinkyAgentState.from_buffer_copy(cuda_teacher._states.detach().cpu().numpy().tobytes()[:state_size])
    assert state_after.ship_idx == 2

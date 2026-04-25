from __future__ import annotations

from contextlib import closing
from pathlib import Path

import gymnasium as gym
import numpy as np
from gymnasium import spaces as gym_spaces

from metta.rl.bitworld import (
    BITWORLD_ACTION_COUNT,
    BUTTON_TO_MASK,
    PACKED_FRAME_SHAPE,
    BitworldRandomButtonMaskPolicy,
    BitworldRandomDpadPolicy,
    bitworld_action_name,
    bitworld_action_names,
    decode_buttons,
    dpad_action_masks,
    encode_buttons,
)
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env, make_external_env
from metta.rl.external_envs.bitworld import BITWORLD_FACTORY_PATH, make_bitworld_puffer_env
from mettagrid.policy.loader import resolve_policy_class_path
from mettagrid.policy.noop import NoopPolicy
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from recipes.external import bitworld


class FakeBitworldEnv(gym.Env):
    observation_space = gym.spaces.Box(low=0, high=15, shape=PACKED_FRAME_SHAPE, dtype=np.uint8)
    action_space = gym.spaces.Discrete(BITWORLD_ACTION_COUNT)

    def __init__(self, max_steps: int = 4):
        self.max_steps = max_steps
        self._rng = np.random.default_rng(0)
        self._step = 0

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        del options
        self._rng = np.random.default_rng(seed)
        self._step = 0
        return self._frame(0), {"seed": seed}

    def step(self, action: int):
        if not self.action_space.contains(action):
            raise ValueError(f"Invalid Bitworld action {action}")
        self._step += 1
        terminated = self._step >= self.max_steps
        reward = float(action & BUTTON_TO_MASK["a"] != 0)
        return self._frame(action), reward, terminated, False, {"action_mask": action}

    def _frame(self, action: int) -> np.ndarray:
        frame = self._rng.integers(0, 16, size=PACKED_FRAME_SHAPE, dtype=np.uint8)
        frame[0] = action
        return frame


def make_fake_bitworld_env() -> FakeBitworldEnv:
    return FakeBitworldEnv()


def test_bitworld_action_mapping_matches_protocol_constants() -> None:
    assert BUTTON_TO_MASK == {
        "up": 1 << 0,
        "down": 1 << 1,
        "left": 1 << 2,
        "right": 1 << 3,
        "select": 1 << 4,
        "a": 1 << 5,
        "b": 1 << 6,
    }
    assert BITWORLD_ACTION_COUNT == 128
    assert encode_buttons(["up", "right", "attack"]) == 41
    assert decode_buttons(41) == ("up", "right", "a")
    assert bitworld_action_name(0) == "noop"
    assert bitworld_action_name(41) == "up+right+a"

    names = bitworld_action_names()
    assert len(names) == BITWORLD_ACTION_COUNT
    assert names[0] == "noop"
    assert names[BUTTON_TO_MASK["a"]] == "a"


def test_fake_bitworld_env_reset_step_shapes_and_determinism() -> None:
    action_trace = [0, encode_buttons(["right"]), encode_buttons(["a"])]
    env_a = FakeBitworldEnv()
    env_b = FakeBitworldEnv()

    obs_a, info_a = env_a.reset(seed=123)
    obs_b, info_b = env_b.reset(seed=123)
    assert obs_a.shape == PACKED_FRAME_SHAPE
    assert obs_a.dtype == np.uint8
    assert np.array_equal(obs_a, obs_b)
    assert info_a == info_b == {"seed": 123}

    for action in action_trace:
        next_a = env_a.step(action)
        next_b = env_b.step(action)
        assert np.array_equal(next_a[0], next_b[0])
        assert next_a[1:] == next_b[1:]


def test_external_env_inspection_accepts_packed_bitworld_box() -> None:
    env_cfg = ExternalEnvironmentConfig(
        api="gymnasium",
        factory_path="tests.rl.test_bitworld_support.make_fake_bitworld_env",
        action_names=tuple(bitworld_action_names()),
    )

    env_info = inspect_external_env(env_cfg)

    assert env_info.num_agents == 1
    assert env_info.single_observation_space.shape == PACKED_FRAME_SHAPE
    assert env_info.single_observation_space.dtype == np.uint8
    assert env_info.single_action_space.n == BITWORLD_ACTION_COUNT
    assert env_info.policy_env_info.observation_kind == "box"
    assert env_info.policy_env_info.action_names[0] == "noop"
    assert env_info.policy_env_info.action_names[BUTTON_TO_MASK["a"]] == "a"


def test_external_bitworld_env_reset_and_step_through_adapter() -> None:
    env_cfg = ExternalEnvironmentConfig(
        api="gymnasium",
        factory_path="tests.rl.test_bitworld_support.make_fake_bitworld_env",
        action_names=tuple(bitworld_action_names()),
    )

    env = make_external_env(env_cfg)
    obs, info = env.reset(seed=7)
    assert obs.shape == PACKED_FRAME_SHAPE
    assert obs.dtype == np.uint8
    assert info == {"seed": 7}

    next_obs, reward, terminated, truncated, step_info = env.step(encode_buttons(["a"]))
    assert next_obs.shape == PACKED_FRAME_SHAPE
    assert next_obs[0] == BUTTON_TO_MASK["a"]
    assert reward == 1.0
    assert terminated is False
    assert truncated is False
    assert step_info == {"action_mask": BUTTON_TO_MASK["a"]}
    env.close()


def test_bitworld_policies_emit_valid_discrete_action_masks() -> None:
    env_info = _bitworld_policy_env_info()
    raw_observations = np.zeros((64, *PACKED_FRAME_SHAPE), dtype=np.uint8)

    noop_actions = np.full(64, -1, dtype=np.int32)
    NoopPolicy(env_info).step_batch(raw_observations, noop_actions)
    assert np.array_equal(noop_actions, np.zeros(64, dtype=np.int32))

    mask_actions = np.full(64, -1, dtype=np.int32)
    BitworldRandomButtonMaskPolicy(env_info, seed=7).step_batch(raw_observations, mask_actions)
    assert np.all((0 <= mask_actions) & (mask_actions < BITWORLD_ACTION_COUNT))

    dpad_actions = np.full(64, -1, dtype=np.int32)
    BitworldRandomDpadPolicy(env_info, seed=7).step_batch(raw_observations, dpad_actions)
    assert set(dpad_actions.tolist()) <= set(dpad_action_masks().tolist())


def test_bitworld_random_policies_are_deterministic_for_same_seed() -> None:
    env_info = _bitworld_policy_env_info()
    raw_observations = np.zeros((32, *PACKED_FRAME_SHAPE), dtype=np.uint8)

    first = np.full(32, -1, dtype=np.int32)
    second = np.full(32, -1, dtype=np.int32)
    BitworldRandomButtonMaskPolicy(env_info, seed=9).step_batch(raw_observations, first)
    BitworldRandomButtonMaskPolicy(env_info, seed=9).step_batch(raw_observations, second)
    assert np.array_equal(first, second)

    first_dpad = np.full(32, -1, dtype=np.int32)
    second_dpad = np.full(32, -1, dtype=np.int32)
    BitworldRandomDpadPolicy(env_info, seed=9).step_batch(raw_observations, first_dpad)
    BitworldRandomDpadPolicy(env_info, seed=9).step_batch(raw_observations, second_dpad)
    assert np.array_equal(first_dpad, second_dpad)


def test_bitworld_policy_shorthands_resolve() -> None:
    assert (
        resolve_policy_class_path("bitworld_random_button_mask") == "metta.rl.bitworld.BitworldRandomButtonMaskPolicy"
    )
    assert resolve_policy_class_path("bitworld_random_dpad") == "metta.rl.bitworld.BitworldRandomDpadPolicy"


def test_bitworld_policy_env_interface_json_round_trip_preserves_box_metadata() -> None:
    original = _bitworld_policy_env_info()
    restored = PolicyEnvInterface.model_validate_json(original.model_dump_json())

    assert restored.observation_kind == "box"
    assert restored.observation_shape == PACKED_FRAME_SHAPE
    assert restored.observation_dtype == "uint8"
    assert restored.observation_low == 0.0
    assert restored.observation_high == 15.0
    assert restored.action_names == bitworld_action_names()
    assert restored.observation_space.shape == PACKED_FRAME_SHAPE
    assert restored.observation_space.dtype == np.uint8


def _bitworld_policy_env_info() -> PolicyEnvInterface:
    return PolicyEnvInterface.from_spaces(
        observation_space=FakeBitworldEnv.observation_space,
        action_space=FakeBitworldEnv.action_space,
        num_agents=1,
        action_names=bitworld_action_names(),
    )


def _write_fake_bitworld_repo(tmp_path: Path) -> Path:
    repo_path = tmp_path / "bitworld"
    module_dir = repo_path / "tools" / "pufferlib"
    module_dir.mkdir(parents=True)
    (module_dir / "bitworld_pufferlib.py").write_text(
        """
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

SCREEN_WIDTH = 2
SCREEN_HEIGHT = 2
FRAME_PIXELS = SCREEN_WIDTH * SCREEN_HEIGHT
ACTION_MASKS = np.arange(36, dtype=np.uint8)
DEFAULT_ACTION_REPEAT = 4


@dataclass(frozen=True)
class EnvironmentSpec:
    name: str
    metric_name: str = "score"
    default_episode_steps: int = 3


@dataclass
class EpisodeStats:
    score: float
    length: int
    episode_return: float


def get_env_spec(name: str) -> EnvironmentSpec:
    return EnvironmentSpec(name=name)


class BitWorldVecEnv:
    def __init__(
        self,
        spec: EnvironmentSpec,
        num_envs: int,
        max_episode_steps: int,
        frame_stack: int = 4,
        fps: int = 0,
        action_repeat: int = DEFAULT_ACTION_REPEAT,
        base_seed: int = 73,
        base_port: int | None = None,
    ) -> None:
        del fps, action_repeat, base_port
        self.spec = spec
        self.num_envs = num_envs
        self.total_agents = num_envs
        self.max_episode_steps = max_episode_steps
        self.frame_stack = frame_stack
        self.base_seed = base_seed
        self.action_count = len(ACTION_MASKS)
        self._obs = np.zeros((num_envs, frame_stack * FRAME_PIXELS), dtype=np.uint8)
        self._steps = np.zeros(num_envs, dtype=np.int32)
        self._returns = np.zeros(num_envs, dtype=np.float32)
        self.closed = False

    def _fill_obs(self) -> None:
        base = np.arange(self._obs.shape[1], dtype=np.uint8)
        for env_id in range(self.num_envs):
            self._obs[env_id] = base + self._steps[env_id]

    def reset(self):
        self._steps[:] = 0
        self._returns[:] = 0.0
        self._fill_obs()
        return self._obs

    def step_discrete(self, action_indices: np.ndarray):
        rewards = action_indices.astype(np.float32)
        self._steps += 1
        self._returns += rewards
        self._fill_obs()
        terminals = self._steps >= self.max_episode_steps
        completed = []
        for env_id in np.flatnonzero(terminals):
            completed.append(
                EpisodeStats(
                    score=float(action_indices[env_id]),
                    length=int(self._steps[env_id]),
                    episode_return=float(self._returns[env_id]),
                )
            )
            self._steps[env_id] = 0
            self._returns[env_id] = 0.0
        return self._obs, rewards, terminals.astype(np.float32), completed

    def close(self) -> None:
        self.closed = True
""",
        encoding="utf-8",
    )
    return repo_path


def test_bitworld_puffer_env_wraps_external_checkout(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    with closing(
        make_bitworld_puffer_env(
            repo_path=str(repo_path),
            env_name="bubble_eats",
            num_envs=2,
            max_episode_steps=2,
            frame_stack=2,
            seed=11,
        )
    ) as env:
        observations, infos = env.reset(seed=13)

        assert infos == []
        assert observations.shape == (2, 2, 2, 2)
        assert observations.dtype == np.float32
        assert observations[0, 0, 0, 1] == np.float32(1.0 / 15.0)

        _observations, rewards, terminals, truncations, infos = env.step(np.asarray([1, 2], dtype=np.int64))
        assert rewards.tolist() == [1.0, 2.0]
        assert terminals.tolist() == [False, False]
        assert truncations.tolist() == [False, False]
        assert infos == []

        _observations, rewards, terminals, truncations, infos = env.step(np.asarray([2, 1], dtype=np.int64))
        assert rewards.tolist() == [2.0, 1.0]
        assert terminals.tolist() == [True, True]
        assert truncations.tolist() == [False, False]
        assert infos == [
            {"episode_return": 3.0, "episode_length": 2, "score": 2.0},
            {"episode_return": 3.0, "episode_length": 2, "score": 1.0},
        ]


def test_inspect_external_env_supports_bitworld_factory(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path=BITWORLD_FACTORY_PATH,
            kwargs={"repo_path": str(repo_path), "env_name": "bubble_eats", "frame_stack": 2},
        )
    )

    assert env_info.num_agents == 1
    assert isinstance(env_info.single_observation_space, gym_spaces.Box)
    assert env_info.single_observation_space.shape is not None
    assert tuple(env_info.single_observation_space.shape) == (2, 2, 2)
    assert isinstance(env_info.single_action_space, gym_spaces.Discrete)
    assert int(env_info.single_action_space.n) == 36
    assert env_info.policy_env_info.observation_kind == "box"


def test_bitworld_recipe_configures_native_external_training(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    tool = bitworld.train(
        bitworld_repo_path=str(repo_path),
        num_envs=2,
        total_timesteps=128,
        episode_steps=2,
        frame_stack=2,
    )

    assert tool.training_env.source == "external"
    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == BITWORLD_FACTORY_PATH
    assert tool.training_env.external.kwargs["repo_path"] == str(repo_path)
    assert tool.training_env.external.kwargs["env_name"] == "bubble_eats"
    assert tool.training_env.external.action_names[:4] == ("noop", "a", "b", "select")
    assert tool.training_env.num_workers == 1
    assert tool.training_env.async_factor == 1
    assert tool.training_env.forward_pass_minibatch_target_size == 2
    assert tool.trainer.batch_size == 128
    assert tool.trainer.minibatch_size == 128

from __future__ import annotations

import json
from contextlib import closing
from pathlib import Path

import gymnasium as gym
import numpy as np
import pytest
import torch
from gymnasium import spaces as gym_spaces
from tensordict import TensorDict

import metta.rl.external_envs.bitworld as bitworld_envs
from metta.agent.policies.bitworld import BitWorldPufferConfig
from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env, make_external_env
from metta.rl.external_envs.bitworld import (
    BITWORLD_FACTORY_PATH,
    DEFAULT_BITWORLD_CONFIG_PATH,
    make_bitworld_puffer_env,
)
from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig
from mettagrid.bitworld import (
    BITWORLD_ACTION_COUNT,
    BITWORLD_ACTION_MASKS,
    BITWORLD_ACTION_NAMES,
    BUTTON_TO_MASK,
    PACKED_FRAME_SHAPE,
    bitworld_action_index,
    bitworld_action_mask,
    bitworld_action_name,
    bitworld_action_names,
    decode_buttons,
    dpad_action_indices,
    dpad_action_masks,
    encode_buttons,
)
from mettagrid.policy.bitworld import BitWorldRandomActionPolicy, BitWorldRandomDpadPolicy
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
        action_mask = bitworld_action_mask(action)
        reward = float(action_mask & BUTTON_TO_MASK["a"] != 0)
        return self._frame(action_mask), reward, terminated, False, {"action_mask": action_mask}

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
    assert BITWORLD_ACTION_COUNT == 27
    assert BITWORLD_ACTION_MASKS.tolist()[:6] == [0, 32, 64, 1, 33, 65]
    assert encode_buttons(["up", "right", "a"]) == 41
    assert decode_buttons(41) == ("up", "right", "a")
    assert bitworld_action_name(0) == "noop"
    assert bitworld_action_name(13) == "right+a"
    assert bitworld_action_mask(13) == encode_buttons(["right", "a"])
    assert bitworld_action_index(encode_buttons(["right", "a"])) == 13
    with pytest.raises(ValueError, match="BitWorld action index"):
        bitworld_action_name(-1)

    names = bitworld_action_names()
    assert len(names) == BITWORLD_ACTION_COUNT
    assert names[0] == "noop"
    assert names == list(BITWORLD_ACTION_NAMES)
    assert names[1] == "a"


def test_fake_bitworld_env_reset_step_shapes_and_determinism() -> None:
    action_trace = [
        bitworld_action_index(0),
        bitworld_action_index(encode_buttons(["right"])),
        bitworld_action_index(encode_buttons(["a"])),
    ]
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
    assert isinstance(env_info.single_action_space, gym_spaces.Discrete)
    assert env_info.single_action_space.n == BITWORLD_ACTION_COUNT
    assert env_info.policy_env_info.observation_kind == "box"
    assert env_info.policy_env_info.action_names[0] == "noop"
    assert env_info.policy_env_info.action_names[bitworld_action_index(BUTTON_TO_MASK["a"])] == "a"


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

    next_obs, reward, terminated, truncated, step_info = env.step(bitworld_action_index(encode_buttons(["a"])))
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
    BitWorldRandomActionPolicy(env_info, seed=7).step_batch(raw_observations, mask_actions)
    assert np.all((0 <= mask_actions) & (mask_actions < BITWORLD_ACTION_COUNT))

    dpad_actions = np.full(64, -1, dtype=np.int32)
    BitWorldRandomDpadPolicy(env_info, seed=7).step_batch(raw_observations, dpad_actions)
    assert set(dpad_actions.tolist()) <= set(dpad_action_indices().tolist())
    assert dpad_action_masks().tolist() == [0, 1, 2, 4, 8]


def test_bitworld_random_policies_are_deterministic_for_same_seed() -> None:
    env_info = _bitworld_policy_env_info()
    raw_observations = np.zeros((32, *PACKED_FRAME_SHAPE), dtype=np.uint8)

    first = np.full(32, -1, dtype=np.int32)
    second = np.full(32, -1, dtype=np.int32)
    BitWorldRandomActionPolicy(env_info, seed=9).step_batch(raw_observations, first)
    BitWorldRandomActionPolicy(env_info, seed=9).step_batch(raw_observations, second)
    assert np.array_equal(first, second)

    first_dpad = np.full(32, -1, dtype=np.int32)
    second_dpad = np.full(32, -1, dtype=np.int32)
    BitWorldRandomDpadPolicy(env_info, seed=9).step_batch(raw_observations, first_dpad)
    BitWorldRandomDpadPolicy(env_info, seed=9).step_batch(raw_observations, second_dpad)
    assert np.array_equal(first_dpad, second_dpad)


def test_bitworld_policy_shorthands_resolve() -> None:
    assert resolve_policy_class_path("bitworld_random_action") == "mettagrid.policy.bitworld.BitWorldRandomActionPolicy"
    assert resolve_policy_class_path("bitworld_random_dpad") == "mettagrid.policy.bitworld.BitWorldRandomDpadPolicy"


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


def test_resolve_bitworld_repo_path_supports_installed_package(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(bitworld_envs.importlib.resources, "files", lambda name: tmp_path)

    assert bitworld_envs.resolve_bitworld_repo_path(bitworld_envs.BITWORLD_PACKAGE_URI) == tmp_path
    assert bitworld_envs.resolve_bitworld_repo_path(Path(bitworld_envs.BITWORLD_PACKAGE_URI)) == tmp_path


def _write_fake_game_config(
    repo_path: Path,
    relative_path: str = DEFAULT_BITWORLD_CONFIG_PATH,
    *,
    min_players: int = 5,
) -> str:
    config_path = repo_path / relative_path
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config_path.write_text(
        json.dumps(
            {
                "gameId": "among_them",
                "minPlayers": min_players,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return relative_path


def _write_fake_bitworld_repo(tmp_path: Path) -> Path:
    repo_path = tmp_path / "bitworld"
    module_dir = repo_path / "pufferlib"
    module_dir.mkdir(parents=True)
    (module_dir / "bitworld_pufferlib.py").write_text(
        """
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from gymnasium import spaces

SCREEN_WIDTH = 2
SCREEN_HEIGHT = 2
FRAME_PIXELS = SCREEN_WIDTH * SCREEN_HEIGHT
SPRITE_PLAYER_FEATURES = 3
OBSERVATION_MODES = {"pixels", "sprite_player"}
ACTION_MASKS = np.asarray(
    [
        0,
        32,
        64,
        1,
        33,
        65,
        2,
        34,
        66,
        4,
        36,
        68,
        8,
        40,
        72,
        5,
        37,
        69,
        9,
        41,
        73,
        6,
        38,
        70,
        10,
        42,
        74,
    ],
    dtype=np.uint8,
)
DEFAULT_ACTION_REPEAT = 4
AMONG_THEM_MAX_PLAYERS = 16


@dataclass(frozen=True)
class EnvironmentSpec:
    name: str
    metric_name: str = "score"
    server_players: int = 1
    default_episode_steps: int = 3
    frame_stack: int = 4
    action_repeat: int = DEFAULT_ACTION_REPEAT
    observation_mode: str = "pixels"
    default_total_timesteps: int = 50_000
    learning_rate: float = 0.001
    horizon: int = 64
    minibatch_size: int = 512
    hidden_size: int = 256


@dataclass
class EpisodeStats:
    score: float
    length: int
    episode_return: float
    tasks_completed: float

    def info(self, metric_name: str) -> dict[str, dict[str, float]]:
        game = {
            "score": float(self.score),
            "tasks_completed": float(self.tasks_completed),
        }
        if metric_name != "score":
            game[metric_name] = float(self.score)
        return {
            "game": game,
            "episode": {
                "length": float(self.length),
                "return": float(self.episode_return),
            },
        }


def get_env_spec(name: str) -> EnvironmentSpec:
    assert name == "among_them"
    return EnvironmentSpec(
        name=name,
        metric_name="task_progress",
        server_players=5,
        frame_stack=1,
        action_repeat=1,
        observation_mode="sprite_player",
    )


def with_server_players(name: str, players: int | None) -> EnvironmentSpec:
    spec = get_env_spec(name)
    if players is None:
        return spec
    return EnvironmentSpec(
        name=spec.name,
        metric_name=spec.metric_name,
        server_players=players,
        default_episode_steps=spec.default_episode_steps,
        frame_stack=spec.frame_stack,
        action_repeat=spec.action_repeat,
        observation_mode=spec.observation_mode,
        default_total_timesteps=spec.default_total_timesteps,
        learning_rate=spec.learning_rate,
        horizon=spec.horizon,
        minibatch_size=spec.minibatch_size,
        hidden_size=spec.hidden_size,
    )


class BitWorldVecEnv:
    def __init__(
        self,
        spec: EnvironmentSpec,
        num_envs: int,
        max_episode_steps: int,
        frame_stack: int = 4,
        action_repeat: int = DEFAULT_ACTION_REPEAT,
        base_seed: int = 73,
        observation_mode: str = "pixels",
    ) -> None:
        del action_repeat
        if observation_mode not in OBSERVATION_MODES:
            raise ValueError(f"unknown observation_mode {observation_mode!r}")
        self.spec = spec
        self.num_envs = num_envs
        self.agents_per_env = spec.server_players
        self.total_agents = num_envs * self.agents_per_env
        self.max_episode_steps = max_episode_steps
        self.frame_stack = frame_stack
        self.observation_mode = observation_mode
        self.base_seed = base_seed
        obs_features = FRAME_PIXELS if observation_mode == "pixels" else SPRITE_PLAYER_FEATURES
        self.single_observation_space = spaces.Box(
            low=0,
            high=15 if observation_mode == "pixels" else 255,
            shape=(frame_stack * obs_features,),
            dtype=np.uint8,
        )
        self._obs = np.zeros((self.total_agents, frame_stack * obs_features), dtype=np.uint8)
        self._steps = np.zeros(num_envs, dtype=np.int32)
        self._returns = np.zeros((num_envs, self.agents_per_env), dtype=np.float32)
        self.closed = False

    def _fill_obs(self) -> None:
        base = np.arange(self._obs.shape[1], dtype=np.uint8)
        for agent_id in range(self.total_agents):
            env_id = agent_id // self.agents_per_env
            self._obs[agent_id] = base + self._steps[env_id] + agent_id

    def reset(self):
        self._steps[:] = 0
        self._returns[:] = 0.0
        self._fill_obs()
        return self._obs

    def step_discrete(self, action_indices: np.ndarray):
        action_indices = np.asarray(action_indices, dtype=np.int64)
        rewards = action_indices.astype(np.float32)
        self._steps += 1
        self._returns += rewards.reshape(self.num_envs, self.agents_per_env)
        self._fill_obs()
        env_terminals = self._steps >= self.max_episode_steps
        terminals = np.repeat(env_terminals, self.agents_per_env)
        completed = []
        for env_id in np.flatnonzero(env_terminals):
            start = env_id * self.agents_per_env
            for agent_offset in range(self.agents_per_env):
                agent_id = start + agent_offset
                completed.append(
                    EpisodeStats(
                        score=float(action_indices[agent_id]),
                        length=int(self._steps[env_id]),
                        episode_return=float(self._returns[env_id, agent_offset]),
                        tasks_completed=float(action_indices[agent_id] > 0),
                    )
                )
            self._steps[env_id] = 0
            self._returns[env_id, :] = 0.0
        return self._obs, rewards, terminals.astype(np.float32), completed

    def close(self) -> None:
        self.closed = True
""",
        encoding="utf-8",
    )
    _write_fake_game_config(repo_path)
    return repo_path


def test_bitworld_among_them_factory_uses_native_puffer_interface(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config_path = _write_fake_game_config(
        repo_path,
        "among_them/pixel.json",
    )

    with closing(
        make_bitworld_puffer_env(
            repo_path=str(repo_path),
            config_path=config_path,
            num_envs=1,
            max_episode_steps=2,
            frame_stack=2,
            observation_mode="pixels",
            seed=11,
        )
    ) as env:
        assert env.num_agents == 5
        env.reset(seed=13)
        _observations, rewards, terminals, truncations, infos = env.step(np.asarray([0, 1, 2, 3, 4], dtype=np.int64))

        assert rewards.tolist() == [0.0, 1.0, 2.0, 3.0, 4.0]
        assert terminals.tolist() == [False, False, False, False, False]
        assert truncations.tolist() == [False, False, False, False, False]
        assert infos == []
        assert env.policy_env_info.observation_kind == "pixels"
        assert env.policy_env_info.observation_shape == (2, 2, 2)
        assert env.policy_env_info.observation_dtype == "uint8"
        assert len(env.policy_env_info.action_names) == 27

        _observations, rewards, terminals, truncations, infos = env.step(np.asarray([5, 6, 7, 8, 9], dtype=np.int64))
        assert rewards.tolist() == [5.0, 6.0, 7.0, 8.0, 9.0]
        assert terminals.tolist() == [True, True, True, True, True]
        assert truncations.tolist() == [False, False, False, False, False]
        assert infos == [
            {
                "game": {"score": 5.0, "tasks_completed": 1.0, "task_progress": 5.0},
                "episode": {"length": 2.0, "return": 5.0},
            },
            {
                "game": {"score": 6.0, "tasks_completed": 1.0, "task_progress": 6.0},
                "episode": {"length": 2.0, "return": 7.0},
            },
            {
                "game": {"score": 7.0, "tasks_completed": 1.0, "task_progress": 7.0},
                "episode": {"length": 2.0, "return": 9.0},
            },
            {
                "game": {"score": 8.0, "tasks_completed": 1.0, "task_progress": 8.0},
                "episode": {"length": 2.0, "return": 11.0},
            },
            {
                "game": {"score": 9.0, "tasks_completed": 1.0, "task_progress": 9.0},
                "episode": {"length": 2.0, "return": 13.0},
            },
        ]


def test_bitworld_among_them_factory_supports_sprite_player_observations(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    with closing(
        make_bitworld_puffer_env(
            repo_path=str(repo_path),
            num_envs=1,
            seed=11,
        )
    ) as env:
        assert env.num_agents == 5
        observations, _info = env.reset(seed=13)
        assert observations.shape == (5, 3)
        assert observations.dtype == np.uint8
        assert env.single_observation_space.shape == (3,)
        assert env.policy_env_info.observation_kind == "sprite_player"
        assert env.policy_env_info.observation_shape == (3,)
        assert env.policy_env_info.observation_dtype == "uint8"
        assert env.policy_env_info.observation_low == 0
        assert env.policy_env_info.observation_high == 255

        observations, rewards, terminals, truncations, infos = env.step(np.asarray([0, 1, 2, 3, 4], dtype=np.int64))
        assert observations.shape == (5, 3)
        assert rewards.tolist() == [0.0, 1.0, 2.0, 3.0, 4.0]
        assert terminals.tolist() == [False, False, False, False, False]
        assert truncations.tolist() == [False, False, False, False, False]
        assert infos == []


def test_bitworld_among_them_factory_supports_player_count(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config_path = _write_fake_game_config(
        repo_path,
        "among_them/p16_pixel.json",
        min_players=16,
    )

    with closing(
        make_bitworld_puffer_env(
            repo_path=str(repo_path),
            config_path=config_path,
            num_envs=1,
            max_episode_steps=2,
            frame_stack=2,
            observation_mode="pixels",
            seed=11,
        )
    ) as env:
        assert env.num_agents == 16
        observations, _info = env.reset(seed=13)
        assert observations.shape == (16, 2, 2, 2)
        assert env.policy_env_info.num_agents == 16


def test_inspect_external_env_supports_bitworld_among_them(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config_path = _write_fake_game_config(
        repo_path,
        "among_them/pixel.json",
    )

    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path=BITWORLD_FACTORY_PATH,
            kwargs={
                "repo_path": str(repo_path),
                "config_path": config_path,
                "frame_stack": 2,
                "observation_mode": "pixels",
            },
        )
    )

    assert env_info.num_agents == 5
    assert isinstance(env_info.single_observation_space, gym_spaces.Box)
    assert env_info.single_observation_space.shape is not None
    assert tuple(env_info.single_observation_space.shape) == (2, 2, 2)
    assert isinstance(env_info.single_action_space, gym_spaces.Discrete)
    assert int(env_info.single_action_space.n) == 27
    assert env_info.policy_env_info.observation_kind == "pixels"
    assert env_info.policy_env_info.observation_shape == (2, 2, 2)


def test_inspect_external_env_supports_bitworld_sprite_player_observations(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path=BITWORLD_FACTORY_PATH,
            kwargs={"repo_path": str(repo_path)},
        )
    )

    assert env_info.num_agents == 5
    assert isinstance(env_info.single_observation_space, gym_spaces.Box)
    assert env_info.single_observation_space.shape is not None
    assert tuple(env_info.single_observation_space.shape) == (3,)
    assert isinstance(env_info.single_action_space, gym_spaces.Discrete)
    assert int(env_info.single_action_space.n) == 27
    assert env_info.policy_env_info.observation_kind == "sprite_player"
    assert env_info.policy_env_info.observation_shape == (3,)
    assert env_info.policy_env_info.observation_high == 255


def test_bitworld_recipe_configures_native_external_training(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config_path = _write_fake_game_config(
        repo_path,
        "among_them/p16_train.json",
        min_players=16,
    )

    tool = bitworld.train(
        bitworld_repo_path=str(repo_path),
        config_path=config_path,
        num_envs=2,
        total_timesteps=128,
    )

    assert tool.training_env.source == "external"
    assert tool.training_env.external is not None
    assert tool.training_env.external.api == "native_puffer"
    assert tool.training_env.external.factory_path == BITWORLD_FACTORY_PATH
    assert tool.training_env.external.kwargs["repo_path"] == str(repo_path)
    assert tool.training_env.external.kwargs["config_path"] == config_path
    assert tool.training_env.external.kwargs["max_episode_steps"] == bitworld.DEFAULT_EPISODE_STEPS
    assert tool.training_env.external.kwargs["frame_stack"] == bitworld.DEFAULT_FRAME_STACK
    assert tool.training_env.external.kwargs["action_repeat"] == bitworld.DEFAULT_ACTION_REPEAT
    assert tool.training_env.external.kwargs["observation_mode"] == bitworld.DEFAULT_OBSERVATION_MODE
    assert "server_players" not in tool.training_env.external.kwargs
    assert tool.training_env.external.action_names[:4] == ("noop", "a", "b", "up")
    assert tool.training_env.num_workers == 1
    assert tool.training_env.async_factor == 1
    assert tool.training_env.forward_pass_minibatch_target_size == 32
    assert tool.trainer.batch_size == 2_048
    assert tool.trainer.minibatch_size == 512
    assert tool.stats_reporter.progress_metric == "env_game/task_progress"
    assert tool.stats_reporter.progress_metric_label == "task_progress"
    assert tool.trainer.optimizer.type == "adam"
    assert tool.trainer.optimizer.learning_rate == 0.001
    assert tool.trainer.optimizer.weight_decay == 0.0
    assert tool.trainer.advantage.reward_centering.enabled is False
    assert tool.trajectory_isolation.slices[0].advantage.gamma == 0.99
    assert tool.trajectory_isolation.slices[0].advantage.reward_centering.enabled is False
    actor_loss = tool.trainer.losses.losses["ppo_actor"]
    critic_loss = tool.trainer.losses.losses["ppo_critic"]
    assert isinstance(actor_loss, PPOActorConfig)
    assert isinstance(critic_loss, PPOCriticConfig)
    assert actor_loss.clip_coef == pytest.approx(0.2)
    assert actor_loss.ent_coef == pytest.approx(0.01)
    assert critic_loss.critic_update == "mse"
    assert critic_loss.vf_coef == pytest.approx(2.0)
    assert critic_loss.vf_clip_coef == pytest.approx(0.2)
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, BitWorldPufferConfig)


def test_bitworld_recipe_uses_metta_training_defaults_with_alternate_game_config(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config_path = _write_fake_game_config(
        repo_path,
        "among_them/pixel_train.json",
    )

    tool = bitworld.train(
        bitworld_repo_path=str(repo_path),
        config_path=config_path,
        num_envs=2,
        total_timesteps=128,
    )

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["config_path"] == config_path
    assert tool.training_env.external.kwargs["observation_mode"] == "sprite_player"
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, BitWorldPufferConfig)
    assert architecture.hidden_size == 256


def test_bitworld_pufferlib_train_mirrors_metta_training_defaults_and_game_config(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)

    tool = bitworld.pufferlib_train(bitworld_repo_path=str(repo_path), total_timesteps=128)

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["repo_path"] == str(repo_path)
    assert tool.training_env.external.kwargs["config_path"] == DEFAULT_BITWORLD_CONFIG_PATH
    assert tool.training_env.external.kwargs["max_episode_steps"] == bitworld.DEFAULT_EPISODE_STEPS
    assert tool.training_env.external.kwargs["frame_stack"] == bitworld.DEFAULT_FRAME_STACK
    assert tool.training_env.external.kwargs["action_repeat"] == bitworld.DEFAULT_ACTION_REPEAT
    assert tool.training_env.external.kwargs["observation_mode"] == bitworld.DEFAULT_OBSERVATION_MODE
    assert "server_players" not in tool.training_env.external.kwargs
    assert "imposter_count" not in tool.training_env.external.kwargs
    assert "button_calls" not in tool.training_env.external.kwargs
    assert tool.training_env.forward_pass_minibatch_target_size == 40
    assert tool.trainer.total_timesteps == 128
    assert tool.trainer.batch_size == 2_560
    assert tool.trainer.minibatch_size == 512
    assert tool.trainer.bptt_horizon == 64
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, BitWorldPufferConfig)
    assert architecture.hidden_size == 256


def test_bitworld_pufferlib_train_accepts_alternate_game_config(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config_path = _write_fake_game_config(
        repo_path,
        "among_them/p16_pixel.json",
        min_players=16,
    )

    tool = bitworld.pufferlib_train(
        bitworld_repo_path=str(repo_path),
        config_path=config_path,
        total_timesteps=128,
    )

    assert tool.training_env.external is not None
    assert tool.training_env.external.kwargs["config_path"] == config_path
    assert tool.training_env.forward_pass_minibatch_target_size == 128
    assert tool.trainer.batch_size == 8_192
    assert tool.trainer.minibatch_size == 512
    architecture = tool.policy_assets["learner0"].architecture
    assert isinstance(architecture, BitWorldPufferConfig)
    assert architecture.hidden_size == 256


def test_bitworld_puffer_policy_supports_sprite_player_and_pixels(tmp_path: Path) -> None:
    repo_path = _write_fake_bitworld_repo(tmp_path)
    config = BitWorldPufferConfig(hidden_size=32)
    pixel_env_info = PolicyEnvInterface.from_spaces(
        observation_space=gym_spaces.Box(low=0, high=15, shape=(2, 128, 128), dtype=np.uint8),
        action_space=gym_spaces.Discrete(27),
        num_agents=5,
        action_names=bitworld_action_names(),
        observation_kind="pixels",
    )

    env_infos = [
        inspect_external_env(
            ExternalEnvironmentConfig(
                api="native_puffer",
                factory_path=BITWORLD_FACTORY_PATH,
                kwargs={"repo_path": str(repo_path)},
            )
        ).policy_env_info,
        pixel_env_info,
    ]

    for env_info in env_infos:
        policy = config.make_policy(env_info)
        policy.initialize_to_environment(env_info, torch.device("cpu"))

        batch_size = 3
        obs = torch.randint(0, 16, (batch_size, *env_info.observation_shape), dtype=torch.uint8)
        td = TensorDict(
            {
                "env_obs": obs,
                "batch": torch.full((batch_size,), batch_size, dtype=torch.long),
                "bptt": torch.ones((batch_size,), dtype=torch.long),
            },
            batch_size=[batch_size],
        )

        policy(td)
        assert td["logits"].shape == (batch_size, int(env_info.action_space.n))
        assert td["values"].shape == (batch_size,)
        assert td["h_values"].shape == (batch_size,)
        assert td["actions"].shape == (batch_size,)

    box_env_info = PolicyEnvInterface.from_spaces(
        observation_space=gym_spaces.Box(low=0, high=15, shape=PACKED_FRAME_SHAPE, dtype=np.uint8),
        action_space=gym_spaces.Discrete(27),
        num_agents=1,
        action_names=bitworld_action_names(),
    )
    with pytest.raises(ValueError, match="pixels and sprite_player"):
        config.make_policy(box_env_info)

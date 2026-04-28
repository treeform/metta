from __future__ import annotations

import hashlib
import importlib.resources
import importlib.util
import sys
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

import pufferlib.spaces as spaces
from mettagrid.bitworld import BITWORLD_ACTION_COUNT, BITWORLD_ACTION_NAMES
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from pufferlib.pufferlib import PufferEnv

_BOX = spaces.Box[0]
_DISCRETE = spaces.Discrete[0]

METTA_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_BITWORLD_REPO_PATH = "../bitworld"
BITWORLD_PACKAGE_URI = "package://bitworld"
DEFAULT_BITWORLD_CONFIG_PATH = "among_them/config.json"
BITWORLD_ENV_NAME = "among_them"
BITWORLD_FACTORY_PATH = "metta.rl.external_envs.bitworld.make_bitworld_puffer_env"
BITWORLD_AMONG_THEM_AGENT_COUNT = 5
BITWORLD_OBSERVATION_MODES = ("pixels", "state")


class BitWorldGameConfig(BaseModel):
    model_config = ConfigDict(extra="allow", populate_by_name=True)

    game_id: str = Field(default=BITWORLD_ENV_NAME, alias="gameId")
    min_players: int = Field(default=BITWORLD_AMONG_THEM_AGENT_COUNT, alias="minPlayers", ge=1)


def resolve_bitworld_repo_path(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> Path:
    if repo_path in (BITWORLD_PACKAGE_URI, Path(BITWORLD_PACKAGE_URI)):
        root = importlib.resources.files("bitworld")
        if not isinstance(root, Path):
            raise FileNotFoundError("BitWorld package is not installed as a filesystem package.")
        return root

    resolved_repo_path = Path(DEFAULT_BITWORLD_REPO_PATH if repo_path is None else repo_path).expanduser()
    if resolved_repo_path.is_absolute():
        return resolved_repo_path.resolve()
    return (METTA_REPO_ROOT / resolved_repo_path).resolve()


def resolve_bitworld_config_path(
    repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str | Path = DEFAULT_BITWORLD_CONFIG_PATH,
) -> Path:
    resolved_config_path = Path(config_path).expanduser()
    if resolved_config_path.is_absolute():
        return resolved_config_path.resolve()
    return (resolve_bitworld_repo_path(repo_path) / resolved_config_path).resolve()


@lru_cache(maxsize=None)
def _load_bitworld_module(repo_path: str) -> ModuleType:
    module_path = resolve_bitworld_repo_path(repo_path) / "pufferlib" / "bitworld_pufferlib.py"
    module_name = f"metta_bitworld_pufferlib_{hashlib.sha1(str(module_path).encode()).hexdigest()[:12]}"
    spec = importlib.util.spec_from_file_location(module_name, module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load BitWorld PufferLib module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def load_bitworld_game_config(
    repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str | Path = DEFAULT_BITWORLD_CONFIG_PATH,
) -> BitWorldGameConfig:
    return BitWorldGameConfig.model_validate_json(resolve_bitworld_config_path(repo_path, config_path).read_text())


def bitworld_env_spec(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> Any:
    root = resolve_bitworld_repo_path(repo_path)
    bitworld = _load_bitworld_module(str(root))
    return bitworld.get_env_spec(BITWORLD_ENV_NAME)


def bitworld_server_players(repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH) -> int:
    return load_bitworld_game_config(repo_path).min_players


class BitWorldPufferEnv(PufferEnv):
    metadata = {"render_modes": []}
    observations: np.ndarray
    rewards: np.ndarray
    terminals: np.ndarray
    truncations: np.ndarray
    masks: np.ndarray

    def __init__(
        self,
        *,
        repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
        config_path: str | Path = DEFAULT_BITWORLD_CONFIG_PATH,
        num_envs: int,
        max_episode_steps: int = 512,
        frame_stack: int = 1,
        action_repeat: int = 1,
        observation_mode: Literal["pixels", "state"] = "state",
        buf: dict[str, Any] | None = None,
        seed: int = 0,
    ) -> None:
        if num_envs < 1:
            raise ValueError(f"num_envs must be >= 1, got {num_envs}")
        if max_episode_steps < 1:
            raise ValueError(f"max_episode_steps must be >= 1, got {max_episode_steps}")
        if frame_stack < 1:
            raise ValueError(f"frame_stack must be >= 1, got {frame_stack}")
        if action_repeat < 1:
            raise ValueError(f"action_repeat must be >= 1, got {action_repeat}")
        if observation_mode not in BITWORLD_OBSERVATION_MODES:
            raise ValueError(f"observation_mode must be one of {BITWORLD_OBSERVATION_MODES}, got {observation_mode!r}")

        self._repo_path = resolve_bitworld_repo_path(repo_path)
        self._config_path = resolve_bitworld_config_path(self._repo_path, config_path)
        game_config = load_bitworld_game_config(self._repo_path, self._config_path)
        self._bitworld = _load_bitworld_module(str(self._repo_path))
        self._spec = self._bitworld.with_server_players(game_config.game_id, game_config.min_players)
        self._num_envs = int(num_envs)
        self._agents_per_env = int(self._spec.server_players)
        max_players = int(self._bitworld.AMONG_THEM_MAX_PLAYERS)
        if not 1 <= self._agents_per_env <= max_players:
            raise ValueError(f"BitWorld {game_config.game_id} players must be between 1 and {max_players}")
        self._max_episode_steps = int(max_episode_steps)
        self._frame_stack = int(frame_stack)
        self._action_repeat = int(action_repeat)
        self._observation_mode = observation_mode
        self._seed = int(seed)
        self._screen_height = int(self._bitworld.SCREEN_HEIGHT)
        self._screen_width = int(self._bitworld.SCREEN_WIDTH)
        if self._observation_mode == "pixels":
            self._observation_shape = (self._frame_stack, self._screen_height, self._screen_width)
            self._observation_high = 15
        else:
            self._observation_shape = (self._frame_stack * int(self._bitworld.STATE_FEATURES),)
            self._observation_high = 255
        self._vecenv = None
        self.num_agents = self._num_envs * self._agents_per_env
        if self._observation_mode == "pixels":
            self._policy_env_info = PolicyEnvInterface(
                action_names=list(BITWORLD_ACTION_NAMES),
                num_agents=self.num_agents,
                observation_shape=self._observation_shape,
                egocentric_shape=(self._screen_height, self._screen_width),
                observation_kind="pixels",
                observation_dtype="uint8",
                observation_low=0,
                observation_high=self._observation_high,
            )
        else:
            self._policy_env_info = PolicyEnvInterface(
                action_names=list(BITWORLD_ACTION_NAMES),
                num_agents=self.num_agents,
                observation_shape=self._observation_shape,
                egocentric_shape=(1, self._observation_shape[0]),
                observation_kind="box",
                observation_dtype="uint8",
                observation_low=0,
                observation_high=self._observation_high,
            )

        self.single_observation_space = _BOX(
            low=0,
            high=self._observation_high,
            shape=self._observation_shape,
            dtype=np.uint8,
        )
        action_count = int(len(self._bitworld.ACTION_MASKS))
        if action_count != BITWORLD_ACTION_COUNT:
            raise ValueError(
                f"BitWorld action count mismatch: Metta expects {BITWORLD_ACTION_COUNT}, "
                f"BitWorld exposes {action_count}"
            )
        self.single_action_space = _DISCRETE(action_count)
        super().__init__(buf=buf)

    @property
    def policy_env_info(self) -> PolicyEnvInterface:
        return self._policy_env_info

    def _replace_vecenv(self, seed: int) -> None:
        if self._vecenv is not None:
            self._vecenv.close()
        self._seed = int(seed)
        self._vecenv = self._bitworld.BitWorldVecEnv(
            spec=self._spec,
            num_envs=self._num_envs,
            max_episode_steps=self._max_episode_steps,
            frame_stack=self._frame_stack,
            action_repeat=self._action_repeat,
            base_seed=self._seed,
            observation_mode=self._observation_mode,
        )
        self._validate_native_observation_space()

    def _validate_native_observation_space(self) -> None:
        assert self._vecenv is not None
        native_space = self._vecenv.single_observation_space
        native_shape = tuple(int(dim) for dim in native_space.shape)
        native_dtype = np.dtype(native_space.dtype)
        native_high = int(np.asarray(native_space.high).max())

        if native_dtype != np.dtype(np.uint8):
            raise ValueError(f"BitWorld native observations must be uint8, got {native_dtype}")

        if self._observation_mode == "pixels":
            native_size = int(np.prod(native_shape))
            expected_size = self._frame_stack * self._screen_height * self._screen_width
            if native_size != expected_size:
                raise ValueError(
                    f"BitWorld pixel observation size mismatch: expected {expected_size}, got {native_size}"
                )
            if native_high != self._observation_high:
                raise ValueError(f"BitWorld pixel observation high mismatch: expected 15, got {native_high}")
            return

        if native_shape != self._observation_shape:
            raise ValueError(
                f"BitWorld state observation shape mismatch: expected {self._observation_shape}, got {native_shape}"
            )
        if native_high != self._observation_high:
            raise ValueError(f"BitWorld state observation high mismatch: expected 255, got {native_high}")

    def _ensure_vecenv(self) -> None:
        if self._vecenv is None:
            self._replace_vecenv(self._seed)

    def _copy_observations(self, raw_observations: np.ndarray) -> None:
        shaped = np.asarray(raw_observations, dtype=np.uint8).reshape(self.num_agents, *self._observation_shape)
        self.observations[:] = shaped

    def reset(self, seed: int | None = None):
        if seed is not None and int(seed) != self._seed:
            self._replace_vecenv(int(seed))
        else:
            self._ensure_vecenv()

        assert self._vecenv is not None
        self._copy_observations(self._vecenv.reset())
        self.rewards[:] = 0.0
        self.terminals[:] = False
        self.truncations[:] = False
        self.masks[:] = True
        return self.observations, []

    def step(self, actions: np.ndarray):
        self._ensure_vecenv()
        assert self._vecenv is not None

        action_values = np.asarray(actions, dtype=np.int64)
        if action_values.ndim == 2:
            if action_values.shape[1] != 1:
                raise ValueError(f"Expected actions shape [num_agents] or [num_agents,1], got {action_values.shape}")
            action_values = action_values[:, 0]
        if action_values.shape != (self.num_agents,):
            raise ValueError(f"Expected {self.num_agents} actions, got shape {action_values.shape}")

        raw_observations, rewards, terminals, completed = self._vecenv.step_discrete(action_values)
        self._copy_observations(raw_observations)
        self.rewards[:] = np.asarray(rewards, dtype=np.float32)
        self.terminals[:] = np.asarray(terminals, dtype=bool)
        self.truncations[:] = False
        self.masks[:] = True

        infos = [stats.info(self._spec.metric_name) for stats in completed]
        return self.observations, self.rewards, self.terminals, self.truncations, infos

    def close(self) -> None:
        if self._vecenv is not None:
            self._vecenv.close()
            self._vecenv = None


def make_bitworld_puffer_env(
    *,
    repo_path: str | Path | None = DEFAULT_BITWORLD_REPO_PATH,
    config_path: str | Path = DEFAULT_BITWORLD_CONFIG_PATH,
    num_envs: int,
    max_episode_steps: int = 512,
    frame_stack: int = 1,
    action_repeat: int = 1,
    observation_mode: Literal["pixels", "state"] = "state",
    buf: dict[str, Any] | None = None,
    seed: int = 0,
) -> BitWorldPufferEnv:
    return BitWorldPufferEnv(
        repo_path=repo_path,
        config_path=config_path,
        num_envs=num_envs,
        max_episode_steps=max_episode_steps,
        frame_stack=frame_stack,
        action_repeat=action_repeat,
        observation_mode=observation_mode,
        buf=buf,
        seed=seed,
    )


__all__ = [
    "BITWORLD_AMONG_THEM_AGENT_COUNT",
    "BITWORLD_ENV_NAME",
    "BITWORLD_FACTORY_PATH",
    "BITWORLD_OBSERVATION_MODES",
    "BITWORLD_PACKAGE_URI",
    "BitWorldGameConfig",
    "BitWorldPufferEnv",
    "DEFAULT_BITWORLD_CONFIG_PATH",
    "DEFAULT_BITWORLD_REPO_PATH",
    "bitworld_env_spec",
    "bitworld_server_players",
    "load_bitworld_game_config",
    "make_bitworld_puffer_env",
    "resolve_bitworld_config_path",
    "resolve_bitworld_repo_path",
]

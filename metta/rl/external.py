from __future__ import annotations

import logging
from contextlib import closing
from dataclasses import dataclass
from typing import Any, Literal, Protocol, cast

import gymnasium as gym
import gymnasium.spaces.utils as space_utils
import numpy as np
from pydantic import Field, model_validator

import pufferlib
import pufferlib.emulation
import pufferlib.spaces
import pufferlib.vector
from mettagrid.base_config import Config
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from mettagrid.util.module import load_symbol
from pufferlib.pufferlib import PufferEnv

logger = logging.getLogger(__name__)


def _to_gym_space(space: Any) -> gym.Space[Any]:
    if isinstance(space, gym.Space):
        return space
    if isinstance(space, pufferlib.spaces.Box):
        low = np.asarray(space.low)
        high = np.asarray(space.high)
        return gym.spaces.Box(low=low, high=high, shape=tuple(int(dim) for dim in space.shape), dtype=space.dtype)
    if isinstance(space, pufferlib.spaces.Discrete):
        return gym.spaces.Discrete(int(space.n))
    if isinstance(space, pufferlib.spaces.MultiDiscrete):
        return gym.spaces.MultiDiscrete(np.asarray(space.nvec, dtype=np.int64))
    raise TypeError(f"Unsupported external space type {type(space).__name__}")


class ExternalEnvironmentConfig(Config):
    api: Literal["gymnasium", "pettingzoo_parallel", "native_puffer"] = "gymnasium"
    env_id: str | None = None
    factory_path: str | None = None
    kwargs: dict[str, Any] = Field(default_factory=dict)
    observation_adapter: str | None = None
    observation_adapter_kwargs: dict[str, Any] = Field(default_factory=dict)
    action_names: tuple[str, ...] = Field(default_factory=tuple)

    @model_validator(mode="after")
    def _validate_source(self) -> "ExternalEnvironmentConfig":
        has_env_id = self.env_id is not None
        has_factory = self.factory_path is not None
        if has_env_id == has_factory:
            raise ValueError("ExternalEnvironmentConfig requires exactly one of env_id or factory_path")
        if self.api != "gymnasium" and self.env_id is not None:
            raise ValueError(
                "env_id is only supported for gymnasium environments; use factory_path for PettingZoo/native_puffer"
            )
        return self


class ObservationAdapter(Protocol):
    def adapt_space(self, space: gym.Space[Any], *, agent: str | None = None) -> gym.Space[Any]: ...

    def adapt_observation(self, observation: Any, *, agent: str | None = None) -> np.ndarray: ...


class CanonicalBoxObservationAdapter:
    """Convert Box observations to the shapes expected by Metta default policies."""

    def adapt_space(self, space: gym.Space[Any], *, agent: str | None = None) -> gym.Space[Any]:
        del agent
        if not isinstance(space, gym.spaces.Box):
            raise TypeError(f"canonical_box adapter requires Box observations, got {type(space).__name__}")
        shape = tuple(int(dim) for dim in space.shape)
        dtype: Any = np.float32 if np.issubdtype(space.dtype, np.floating) else np.dtype(space.dtype).type
        if len(shape) == 1:
            return gym.spaces.Box(self._scalar_low(space), self._scalar_high(space), shape=shape, dtype=dtype)
        if len(shape) == 2:
            return gym.spaces.Box(self._scalar_low(space), self._scalar_high(space), shape=(1, *shape), dtype=dtype)
        if len(shape) == 3 and self._looks_channel_last(shape):
            return gym.spaces.Box(
                self._scalar_low(space),
                self._scalar_high(space),
                shape=(shape[2], shape[0], shape[1]),
                dtype=dtype,
            )
        return gym.spaces.Box(self._scalar_low(space), self._scalar_high(space), shape=shape, dtype=dtype)

    def adapt_observation(self, observation: Any, *, agent: str | None = None) -> np.ndarray:
        del agent
        obs = np.asarray(observation)
        if np.issubdtype(obs.dtype, np.floating):
            obs = obs.astype(np.float32, copy=False)
        if obs.ndim == 2:
            return obs[None, ...]
        if obs.ndim == 3 and self._looks_channel_last(obs.shape):
            return np.moveaxis(obs, -1, 0)
        return obs

    @staticmethod
    def _looks_channel_last(shape: tuple[int, ...]) -> bool:
        return len(shape) == 3 and shape[-1] <= 4 and shape[0] > 4

    @staticmethod
    def _scalar_low(space: gym.spaces.Box) -> float:
        return float(np.min(space.low)) if np.isfinite(space.low).all() else -1.0

    @staticmethod
    def _scalar_high(space: gym.spaces.Box) -> float:
        return float(np.max(space.high)) if np.isfinite(space.high).all() else 1.0


class FlattenObservationAdapter:
    """Flatten arbitrary Gymnasium observations into a 1-D float32 Box."""

    def __init__(self) -> None:
        self._spaces: dict[str | None, gym.Space[Any]] = {}

    def adapt_space(self, space: gym.Space[Any], *, agent: str | None = None) -> gym.Space[Any]:
        self._spaces[agent] = space
        flat_space = space_utils.flatten_space(space)
        if not isinstance(flat_space, gym.spaces.Box):
            raise TypeError(f"Flattened observation space must be Box, got {type(flat_space).__name__}")
        return gym.spaces.Box(
            low=np.asarray(flat_space.low, dtype=np.float32),
            high=np.asarray(flat_space.high, dtype=np.float32),
            shape=flat_space.shape,
            dtype=np.float32,
        )

    def adapt_observation(self, observation: Any, *, agent: str | None = None) -> np.ndarray:
        space = self._spaces.get(agent)
        if space is None:
            raise RuntimeError("FlattenObservationAdapter.adapt_space must be called before adapt_observation")
        return np.asarray(space_utils.flatten(space, observation), dtype=np.float32)


class StackDictObservationAdapter:
    """Stack selected dict entries into a channel-first Box observation."""

    def __init__(self, *, keys: list[str], reference_key: str | None = None, dtype: str = "float32") -> None:
        if not keys:
            raise ValueError("stack_dict adapter requires at least one key")
        self.keys = list(keys)
        self.reference_key = reference_key or keys[0]
        self.dtype = np.dtype(dtype)

    def adapt_space(self, space: gym.Space[Any], *, agent: str | None = None) -> gym.Space[Any]:
        del agent
        if not isinstance(space, gym.spaces.Dict):
            raise TypeError(f"stack_dict adapter requires Dict observations, got {type(space).__name__}")
        height, width = self._spatial_shape(space)
        channels = sum(self._channel_count(space.spaces[key]) for key in self.keys)
        return gym.spaces.Box(low=-np.inf, high=np.inf, shape=(channels, height, width), dtype=self.dtype.type)

    def adapt_observation(self, observation: Any, *, agent: str | None = None) -> np.ndarray:
        del agent
        if not isinstance(observation, dict):
            raise TypeError(f"stack_dict adapter requires dict observations, got {type(observation).__name__}")
        height, width = self._spatial_shape_from_observation(observation)
        planes = [self._as_planes(observation[key], height=height, width=width) for key in self.keys]
        return np.concatenate(planes, axis=0).astype(self.dtype, copy=False)

    def _spatial_shape(self, space: gym.spaces.Dict) -> tuple[int, int]:
        if self.reference_key not in space.spaces:
            raise KeyError(f"stack_dict adapter reference_key={self.reference_key!r} not found in observation space")
        ref_space = space.spaces[self.reference_key]
        if not isinstance(ref_space, gym.spaces.Box):
            raise TypeError("stack_dict reference_key must refer to a Box observation")
        if len(ref_space.shape) == 2:
            return int(ref_space.shape[0]), int(ref_space.shape[1])
        if len(ref_space.shape) == 3:
            if ref_space.shape[0] <= 4 and ref_space.shape[1] > 4:
                return int(ref_space.shape[1]), int(ref_space.shape[2])
            return int(ref_space.shape[0]), int(ref_space.shape[1])
        raise ValueError(f"Unsupported reference shape for stack_dict adapter: {ref_space.shape}")

    def _spatial_shape_from_observation(self, observation: dict[str, Any]) -> tuple[int, int]:
        ref_obs = np.asarray(observation[self.reference_key])
        if ref_obs.ndim == 2:
            return int(ref_obs.shape[0]), int(ref_obs.shape[1])
        if ref_obs.ndim == 3:
            if ref_obs.shape[0] <= 4 and ref_obs.shape[1] > 4:
                return int(ref_obs.shape[1]), int(ref_obs.shape[2])
            if ref_obs.shape[-1] <= 4 and ref_obs.shape[0] > 4:
                return int(ref_obs.shape[0]), int(ref_obs.shape[1])
        raise ValueError(f"Unsupported reference observation shape for stack_dict adapter: {ref_obs.shape}")

    def _channel_count(self, space: gym.Space[Any]) -> int:
        if isinstance(space, gym.spaces.Box):
            if len(space.shape) <= 2:
                return 1
            if len(space.shape) == 3 and space.shape[-1] <= 4 and space.shape[0] > 4:
                return int(space.shape[-1])
            return int(space.shape[0])
        if isinstance(space, gym.spaces.Discrete):
            return 1
        raise TypeError(f"Unsupported subspace for stack_dict adapter: {type(space).__name__}")

    def _as_planes(self, value: Any, *, height: int, width: int) -> np.ndarray:
        if np.isscalar(value):
            return np.full((1, height, width), float(cast(Any, value)), dtype=self.dtype)
        arr = np.asarray(value)
        if arr.ndim == 0:
            return np.full((1, height, width), float(arr.item()), dtype=self.dtype)
        if arr.ndim == 1:
            if arr.size != 1:
                raise ValueError(f"Cannot stack 1-D observation of shape {arr.shape} into image planes")
            return np.full((1, height, width), float(arr.reshape(-1)[0]), dtype=self.dtype)
        if arr.ndim == 2:
            return arr[None, ...].astype(self.dtype, copy=False)
        if arr.ndim == 3 and arr.shape[-1] <= 4 and arr.shape[0] > 4:
            return np.moveaxis(arr, -1, 0).astype(self.dtype, copy=False)
        if arr.ndim == 3:
            return arr.astype(self.dtype, copy=False)
        raise ValueError(f"Unsupported observation shape for stack_dict adapter: {arr.shape}")


_ADAPTER_REGISTRY: dict[str, type[Any]] = {
    "canonical_box": CanonicalBoxObservationAdapter,
    "flatten": FlattenObservationAdapter,
    "stack_dict": StackDictObservationAdapter,
}


class GymnasiumObservationAdapterWrapper(gym.ObservationWrapper):
    def __init__(self, env: gym.Env[Any, Any], adapter: ObservationAdapter):
        super().__init__(env)
        self.adapter = adapter
        self.observation_space = adapter.adapt_space(env.observation_space)

    def observation(self, observation: Any) -> np.ndarray:
        return self.adapter.adapt_observation(observation)


class PettingZooObservationAdapterWrapper:
    def __init__(self, env: Any, adapter: ObservationAdapter):
        self.env = env
        self.adapter = adapter
        self.possible_agents = list(env.possible_agents)
        self.agents = list(getattr(env, "agents", self.possible_agents))
        self.metadata = getattr(env, "metadata", {})
        self.render_mode = getattr(env, "render_mode", None)
        self._observation_spaces = {
            agent: adapter.adapt_space(env.observation_space(agent), agent=agent) for agent in self.possible_agents
        }

    def reset(self, seed: int | None = None, options: dict[str, Any] | None = None):
        try:
            observations, infos = self.env.reset(seed=seed, options=options)
        except TypeError:
            observations, infos = self.env.reset(seed=seed)
        self.agents = list(getattr(self.env, "agents", self.possible_agents))
        return (
            {agent: self.adapter.adapt_observation(obs, agent=agent) for agent, obs in observations.items()},
            infos,
        )

    def step(self, actions: dict[str, Any]):
        observations, rewards, terminations, truncations, infos = self.env.step(actions)
        self.agents = list(getattr(self.env, "agents", self.possible_agents))
        transformed = {agent: self.adapter.adapt_observation(obs, agent=agent) for agent, obs in observations.items()}
        return transformed, rewards, terminations, truncations, infos

    def observation_space(self, agent: str) -> gym.Space[Any]:
        return self._observation_spaces[agent]

    def action_space(self, agent: str) -> gym.Space[Any]:
        return self.env.action_space(agent)

    def render(self):
        return self.env.render()

    def close(self) -> None:
        self.env.close()

    def __getattr__(self, name: str) -> Any:
        return getattr(self.env, name)


@dataclass
class ExternalEnvInfo:
    num_agents: int
    single_observation_space: gym.Space[Any]
    single_action_space: gym.Space[Any]
    policy_env_info: PolicyEnvInterface


def _load_observation_adapter(cfg: ExternalEnvironmentConfig, space: gym.Space[Any]) -> ObservationAdapter:
    adapter_name = cfg.observation_adapter
    if adapter_name is None:
        if isinstance(space, gym.spaces.Box):
            return CanonicalBoxObservationAdapter()
        return FlattenObservationAdapter()
    adapter_cls = _ADAPTER_REGISTRY.get(adapter_name)
    if adapter_cls is None:
        adapter_cls = load_symbol(adapter_name)
    if not callable(adapter_cls):
        raise TypeError(f"Observation adapter {adapter_name!r} is not callable")
    return cast(ObservationAdapter, adapter_cls(**cfg.observation_adapter_kwargs))


def _build_raw_env(cfg: ExternalEnvironmentConfig) -> Any:
    if cfg.env_id is not None:
        if cfg.api != "gymnasium":
            raise ValueError("env_id is only supported for gymnasium environments")
        return gym.make(cfg.env_id, **cfg.kwargs)

    assert cfg.factory_path is not None
    factory = load_symbol(cfg.factory_path)
    if not callable(factory):
        raise TypeError(f"Loaded external env factory {cfg.factory_path!r} is not callable")
    return factory(**cfg.kwargs)


def _build_adapted_env(cfg: ExternalEnvironmentConfig) -> Any:
    if cfg.api == "native_puffer":
        raise ValueError("native_puffer environments do not use gymnasium observation adapters")

    env = _build_raw_env(cfg)
    if cfg.api == "gymnasium":
        adapter = _load_observation_adapter(cfg, env.observation_space)
        return GymnasiumObservationAdapterWrapper(env, adapter)

    possible_agents = list(getattr(env, "possible_agents", ()))
    if not possible_agents:
        raise ValueError("PettingZoo external environments must define non-empty possible_agents")
    adapter = _load_observation_adapter(cfg, env.observation_space(possible_agents[0]))
    return PettingZooObservationAdapterWrapper(env, adapter)


def make_external_env(cfg: ExternalEnvironmentConfig) -> Any:
    if cfg.api == "native_puffer":
        assert cfg.factory_path is not None
        factory = load_symbol(cfg.factory_path)
        if not callable(factory):
            raise TypeError(f"Loaded native external env factory {cfg.factory_path!r} is not callable")
        env = factory(num_envs=1, buf=None, seed=0, **cfg.kwargs)
        if not isinstance(env, PufferEnv):
            raise TypeError(
                f"native_puffer external env factories must return a pufferlib.PufferEnv, got {type(env).__name__}"
            )
        return env
    return _build_adapted_env(cfg)


def inspect_external_env(cfg: ExternalEnvironmentConfig) -> ExternalEnvInfo:
    with closing(make_external_env(cfg)) as env:
        if cfg.api == "native_puffer":
            observation_space = _to_gym_space(env.single_observation_space)
            action_space = _to_gym_space(env.single_action_space)
            num_agents = int(env.num_agents)
        elif cfg.api == "gymnasium":
            observation_space = env.observation_space
            action_space = env.action_space
            num_agents = 1
        else:
            possible_agents = list(env.possible_agents)
            observation_space = env.observation_space(possible_agents[0])
            action_space = env.action_space(possible_agents[0])
            num_agents = len(possible_agents)
            for agent in possible_agents[1:]:
                if env.observation_space(agent) != observation_space:
                    raise ValueError("External PettingZoo environments must use identical observation spaces")
                if env.action_space(agent) != action_space:
                    raise ValueError("External PettingZoo environments must use identical action spaces")

        if not isinstance(action_space, gym.spaces.Discrete):
            raise TypeError(
                f"External training currently supports only Discrete action spaces, got {type(action_space).__name__}"
            )
        if not isinstance(observation_space, gym.spaces.Box):
            raise TypeError(
                "Observation adapters must produce Box observations for external training, "
                f"got {type(observation_space).__name__}"
            )

        if hasattr(env, "policy_env_info"):
            policy_env_info = env.policy_env_info
            if not isinstance(policy_env_info, PolicyEnvInterface):
                raise TypeError(f"env.policy_env_info must be PolicyEnvInterface, got {type(policy_env_info).__name__}")
        else:
            policy_env_info = PolicyEnvInterface.from_spaces(
                observation_space=observation_space,
                action_space=action_space,
                num_agents=num_agents,
                action_names=list(cfg.action_names) if cfg.action_names else None,
            )
        return ExternalEnvInfo(
            num_agents=num_agents,
            single_observation_space=observation_space,
            single_action_space=action_space,
            policy_env_info=policy_env_info,
        )


def make_external_env_func(
    cfg: ExternalEnvironmentConfig,
    buf: dict[str, Any] | None = None,
    seed: int | None = 0,
):
    env = _build_adapted_env(cfg)
    resolved_seed = 0 if seed is None else seed
    if cfg.api == "gymnasium":
        return pufferlib.emulation.GymnasiumPufferEnv(env=env, buf=buf, seed=resolved_seed)
    return pufferlib.emulation.PettingZooPufferEnv(env=env, buf=buf, seed=resolved_seed)


def make_external_vecenv(
    cfg: ExternalEnvironmentConfig,
    vectorization: str,
    num_envs: int = 1,
    batch_size: int | None = None,
    num_workers: int = 1,
    **kwargs,
) -> Any:
    if cfg.api == "native_puffer":
        assert cfg.factory_path is not None
        factory = load_symbol(cfg.factory_path)
        if not callable(factory):
            raise TypeError(f"Loaded native external env factory {cfg.factory_path!r} is not callable")
        return pufferlib.vector.make(
            factory,
            env_kwargs={"num_envs": num_envs, **cfg.kwargs},
            backend=pufferlib.PufferEnv,
            num_envs=1,
        )

    is_serial = vectorization == "serial" or num_workers == 1
    if is_serial:
        vectorizer_cls = pufferlib.vector.Serial
    elif vectorization == "multiprocessing":
        vectorizer_cls = pufferlib.vector.Multiprocessing
    else:
        raise ValueError("Invalid vectorization mode for external envs (serial/multiprocessing)")

    return pufferlib.vector.make(
        make_external_env_func,
        env_kwargs={"cfg": cfg},
        backend=vectorizer_cls,  # type: ignore[arg-type]
        num_envs=num_envs,
        num_workers=num_workers,
        batch_size=batch_size or num_envs,
        **kwargs,
    )


__all__ = [
    "CanonicalBoxObservationAdapter",
    "ExternalEnvInfo",
    "ExternalEnvironmentConfig",
    "FlattenObservationAdapter",
    "StackDictObservationAdapter",
    "inspect_external_env",
    "make_external_env",
    "make_external_vecenv",
]

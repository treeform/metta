from __future__ import annotations

from typing import Any

import numpy as np
from external_envs.popgym.cartpole import NativeCartPoleTask, is_owned_cartpole_env
from external_envs.popgym.discrete import is_supported_popgym_env, make_popgym_task

import pufferlib.spaces as spaces
from pufferlib import PufferEnv

_BOX = spaces.Box[0]
_DISCRETE = spaces.Discrete[0]


def _flat_bounds(space: spaces.Space) -> tuple[np.ndarray, np.ndarray]:
    if isinstance(space, spaces.Discrete):
        return np.zeros(space.n, dtype=np.float32), np.ones(space.n, dtype=np.float32)
    if isinstance(space, spaces.MultiDiscrete):
        flat_dim = int(np.sum(space.nvec))
        return np.zeros(flat_dim, dtype=np.float32), np.ones(flat_dim, dtype=np.float32)
    if isinstance(space, spaces.Box):
        low = np.asarray(space.low, dtype=np.float32).reshape(-1)
        high = np.asarray(space.high, dtype=np.float32).reshape(-1)
        return low, high
    raise TypeError(f"Unsupported native space type: {type(space).__name__}")


def _encode_space(space: spaces.Space, values: np.ndarray) -> np.ndarray:
    if isinstance(space, spaces.Discrete):
        flat_values = np.asarray(values, dtype=np.int64).reshape(-1)
        encoded = np.zeros((flat_values.shape[0], int(space.n)), dtype=np.float32)
        encoded[np.arange(flat_values.shape[0]), flat_values] = 1.0
        return encoded
    if isinstance(space, spaces.MultiDiscrete):
        array = np.asarray(values, dtype=np.int64)
        if array.ndim == 1:
            array = array.reshape(-1, len(space.nvec))
        parts = []
        for idx, n in enumerate(space.nvec.tolist()):
            part = np.zeros((array.shape[0], int(n)), dtype=np.float32)
            part[np.arange(array.shape[0]), array[:, idx]] = 1.0
            parts.append(part)
        return np.concatenate(parts, axis=1)
    if isinstance(space, spaces.Box):
        array = np.asarray(values, dtype=np.float32)
        return array.reshape(array.shape[0], -1)
    raise TypeError(f"Unsupported native space type: {type(space).__name__}")


def _null_actions(space: spaces.Space, count: int) -> np.ndarray:
    if isinstance(space, spaces.Discrete):
        return np.zeros(count, dtype=np.int64)
    if isinstance(space, spaces.MultiDiscrete):
        return np.zeros((count, len(space.nvec)), dtype=np.int64)
    if isinstance(space, spaces.Box):
        action = np.zeros((count, *space.shape), dtype=space.dtype)
        if np.all(action >= space.low) and np.all(action <= space.high):
            return action
        return np.broadcast_to(space.low, (count, *space.shape)).copy()
    raise TypeError(f"Unsupported native space type: {type(space).__name__}")


class _FlatObservationEncoding:
    def __init__(
        self,
        *,
        observation_space: spaces.Space,
        previous_action_space: spaces.Space | None,
        antialias: bool,
    ) -> None:
        self._observation_space = observation_space
        self._previous_action_space = previous_action_space
        self._antialias = antialias

        parts_low: list[np.ndarray] = []
        parts_high: list[np.ndarray] = []
        for space in self._component_spaces:
            low, high = _flat_bounds(space)
            parts_low.append(low)
            parts_high.append(high)
        self.single_observation_space = _BOX(
            low=np.concatenate(parts_low).astype(np.float32, copy=False),
            high=np.concatenate(parts_high).astype(np.float32, copy=False),
            dtype=np.float32,
        )

    @property
    def _component_spaces(self) -> tuple[spaces.Space, ...]:
        spaces_list: list[spaces.Space] = [self._observation_space]
        if self._previous_action_space is not None:
            spaces_list.append(self._previous_action_space)
        if self._antialias:
            spaces_list.append(_DISCRETE(2))
        return tuple(spaces_list)

    def encode(
        self,
        *,
        observations: np.ndarray,
        previous_actions: np.ndarray | None,
        is_t0: bool,
    ) -> np.ndarray:
        parts = [_encode_space(self._observation_space, observations)]
        if self._previous_action_space is not None:
            assert previous_actions is not None
            parts.append(_encode_space(self._previous_action_space, previous_actions))
        if self._antialias:
            flag = np.full(observations.shape[0], int(is_t0), dtype=np.int64)
            parts.append(_encode_space(_DISCRETE(2), flag))
        return np.concatenate(parts, axis=1)


class PopgymPufferEnv(PufferEnv):
    metadata = {"render_modes": []}

    def __init__(
        self,
        *,
        env_id: str,
        num_envs: int,
        antialias: bool = False,
        previous_action: bool = False,
        discrete_action: bool = False,
        count_recall_fix_action_space: bool = False,
        count_recall_error_clamp: float | None = None,
        buf: dict[str, Any] | None = None,
        seed: int = 0,
    ) -> None:
        if num_envs < 1:
            raise ValueError(f"num_envs must be >= 1, got {num_envs}")
        if count_recall_fix_action_space and not env_id.startswith("popgym-CountRecall"):
            raise ValueError("count_recall_fix_action_space is only supported for POPGym CountRecall envs")
        if count_recall_error_clamp is not None:
            if not env_id.startswith("popgym-CountRecall"):
                raise ValueError("count_recall_error_clamp is only supported for POPGym CountRecall envs")
            if count_recall_error_clamp <= 0:
                raise ValueError(f"count_recall_error_clamp must be > 0, got {count_recall_error_clamp}")

        if is_owned_cartpole_env(env_id):
            self._task = NativeCartPoleTask(env_id=env_id, num_envs=num_envs, seed=seed)
        elif is_supported_popgym_env(env_id):
            self._task = make_popgym_task(
                env_id=env_id,
                num_envs=num_envs,
                seed=seed,
                count_recall_fix_action_space=count_recall_fix_action_space,
                count_recall_error_clamp=count_recall_error_clamp,
            )
        else:
            raise ValueError(f"Unsupported native POPGym env_id={env_id!r}")

        self._env_id = env_id
        self._num_envs = int(num_envs)
        self._seed = int(seed)
        self._previous_action = bool(previous_action)
        self._antialias = bool(antialias)
        self._base_action_space = self._task.action_space
        self._discrete_action = bool(discrete_action and isinstance(self._base_action_space, spaces.MultiDiscrete))
        self._encoding = _FlatObservationEncoding(
            observation_space=self._task.observation_space,
            previous_action_space=self._base_action_space if self._previous_action else None,
            antialias=self._antialias,
        )
        self.single_observation_space = self._encoding.single_observation_space
        if self._discrete_action:
            n = int(np.prod(self._base_action_space.nvec))
            self.single_action_space = _DISCRETE(n)
            self._discrete_action_nvec = np.asarray(self._base_action_space.nvec, dtype=np.int64)
        else:
            self.single_action_space = self._base_action_space
            self._discrete_action_nvec = None
        self.num_agents = self._num_envs

        self._done = np.ones(self._num_envs, dtype=bool)
        self._episode_lengths = np.zeros(self._num_envs, dtype=np.int32)
        self._episode_returns = np.zeros(self._num_envs, dtype=np.float32)
        self._prev_actions = _null_actions(self._base_action_space, self._num_envs) if self._previous_action else None

        super().__init__(buf=buf)

    def _decoded_actions(self, actions: np.ndarray) -> np.ndarray:
        if isinstance(self.single_action_space, spaces.Discrete):
            action_values = np.asarray(actions, dtype=np.int64)
            if action_values.ndim == 2:
                if action_values.shape[1] != 1:
                    raise ValueError(
                        f"Expected step actions shape [num_agents] or [num_agents,1], got {action_values.shape}"
                    )
                action_values = action_values[:, 0]
            if action_values.ndim != 1 or action_values.shape[0] != self._num_envs:
                raise ValueError(f"Expected {self._num_envs} actions, got shape {action_values.shape}")
            if self._discrete_action_nvec is None:
                return action_values
            decoded = np.unravel_index(action_values, self._discrete_action_nvec)
            return np.stack(decoded, axis=1).astype(np.int64, copy=False)

        action_values = np.asarray(actions, dtype=np.int64)
        if action_values.ndim == 1:
            action_values = action_values.reshape(self._num_envs, -1)
        expected_shape = (self._num_envs, len(self.single_action_space.nvec))
        if action_values.shape != expected_shape:
            raise ValueError(f"Expected action shape {expected_shape}, got {action_values.shape}")
        return action_values

    def _reset_slots(self, slot_ids: np.ndarray) -> None:
        if slot_ids.size == 0:
            return
        if self._prev_actions is not None:
            self._prev_actions[slot_ids] = _null_actions(self._base_action_space, slot_ids.size)
        self._episode_lengths[slot_ids] = 0
        self._episode_returns[slot_ids] = 0.0
        self._done[slot_ids] = False
        raw_obs = self._task.reset(slot_ids)
        previous_actions = self._prev_actions[slot_ids] if self._prev_actions is not None else None
        self.observations[slot_ids] = self._encoding.encode(
            observations=raw_obs,
            previous_actions=previous_actions,
            is_t0=True,
        )
        self.rewards[slot_ids] = 0.0
        self.terminals[slot_ids] = False
        self.truncations[slot_ids] = False
        self.masks[slot_ids] = True

    def reset(self, seed: int | None = None):
        if seed is not None:
            self._seed = int(seed)
            self._task.reseed(self._seed)
        slot_ids = np.arange(self._num_envs, dtype=np.int64)
        self._reset_slots(slot_ids)
        return self.observations, []

    def step(self, actions: np.ndarray):
        decoded_actions = self._decoded_actions(actions)
        infos: list[dict[str, Any]] = []

        auto_reset_mask = self._done.copy()
        auto_reset_slots = np.flatnonzero(auto_reset_mask)
        if auto_reset_slots.size:
            self._reset_slots(auto_reset_slots)

        stepped_slots = np.flatnonzero(~auto_reset_mask)
        if stepped_slots.size == 0:
            return self.observations, self.rewards, self.terminals, self.truncations, infos

        stepped_actions = decoded_actions[stepped_slots]
        raw_obs, rewards, terminals, truncations = self._task.step(stepped_slots, stepped_actions)
        if self._prev_actions is not None:
            self._prev_actions[stepped_slots] = stepped_actions
            previous_actions = self._prev_actions[stepped_slots]
        else:
            previous_actions = None

        self.observations[stepped_slots] = self._encoding.encode(
            observations=raw_obs,
            previous_actions=previous_actions,
            is_t0=False,
        )
        self.rewards[stepped_slots] = rewards
        self.terminals[stepped_slots] = terminals
        self.truncations[stepped_slots] = truncations
        self.masks[stepped_slots] = True
        self._episode_lengths[stepped_slots] += 1
        self._episode_returns[stepped_slots] += rewards
        self._done[stepped_slots] = terminals | truncations

        done_slots = stepped_slots[self._done[stepped_slots]]
        for slot_id in done_slots.tolist():
            infos.append(
                {
                    "episode_return": float(self._episode_returns[slot_id]),
                    "episode_length": int(self._episode_lengths[slot_id]),
                }
            )

        return self.observations, self.rewards, self.terminals, self.truncations, infos

    def close(self) -> None:
        return None

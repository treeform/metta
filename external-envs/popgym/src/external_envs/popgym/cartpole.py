from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

import pufferlib.spaces as spaces

_BOX = spaces.Box[0]
_DISCRETE = spaces.Discrete[0]


@dataclass(frozen=True)
class CartPoleVariant:
    observation_indices: tuple[int, ...]
    observation_high: np.ndarray
    max_episode_length: int
    reward_per_step: float
    reset_indices: tuple[int, ...] | None = None
    noise_sigma: float | None = None


_POSITION_ONLY_HIGH = np.array([4.8, 0.41887903], dtype=np.float32)
_VELOCITY_ONLY_HIGH = np.array([np.inf, np.inf], dtype=np.float32)
_STANDARD_HIGH = np.array([4.8, np.inf, 0.41887903, np.inf], dtype=np.float32)


CARTPOLE_VARIANTS: dict[str, CartPoleVariant] = {
    "CartPole-v1": CartPoleVariant(
        observation_indices=(0, 1, 2, 3),
        observation_high=_STANDARD_HIGH,
        max_episode_length=500,
        reward_per_step=1.0,
    ),
    "popgym-PositionOnlyCartPoleEasy-v0": CartPoleVariant(
        observation_indices=(0, 2),
        observation_high=_POSITION_ONLY_HIGH,
        max_episode_length=200,
        reward_per_step=1.0 / 200.0,
    ),
    "popgym-PositionOnlyCartPoleMedium-v0": CartPoleVariant(
        observation_indices=(0, 2),
        observation_high=_POSITION_ONLY_HIGH,
        max_episode_length=400,
        reward_per_step=1.0 / 400.0,
    ),
    "popgym-PositionOnlyCartPoleHard-v0": CartPoleVariant(
        observation_indices=(0, 2),
        observation_high=_POSITION_ONLY_HIGH,
        max_episode_length=600,
        reward_per_step=1.0 / 600.0,
    ),
    "popgym-VelocityOnlyCartpoleEasy-v0": CartPoleVariant(
        observation_indices=(1, 3),
        reset_indices=(0, 2),
        observation_high=_VELOCITY_ONLY_HIGH,
        max_episode_length=200,
        reward_per_step=1.0 / 200.0,
    ),
    "popgym-VelocityOnlyCartpoleMedium-v0": CartPoleVariant(
        observation_indices=(1, 3),
        reset_indices=(0, 2),
        observation_high=_VELOCITY_ONLY_HIGH,
        max_episode_length=400,
        reward_per_step=1.0 / 400.0,
    ),
    "popgym-VelocityOnlyCartpoleHard-v0": CartPoleVariant(
        observation_indices=(1, 3),
        reset_indices=(0, 2),
        observation_high=_VELOCITY_ONLY_HIGH,
        max_episode_length=600,
        reward_per_step=1.0 / 600.0,
    ),
    "popgym-NoisyPositionOnlyCartPoleEasy-v0": CartPoleVariant(
        observation_indices=(0, 2),
        observation_high=_POSITION_ONLY_HIGH,
        max_episode_length=200,
        reward_per_step=1.0 / 200.0,
        noise_sigma=0.1,
    ),
    "popgym-NoisyPositionOnlyCartPoleMedium-v0": CartPoleVariant(
        observation_indices=(0, 2),
        observation_high=_POSITION_ONLY_HIGH,
        max_episode_length=200,
        reward_per_step=1.0 / 200.0,
        noise_sigma=0.2,
    ),
    "popgym-NoisyPositionOnlyCartPoleHard-v0": CartPoleVariant(
        observation_indices=(0, 2),
        observation_high=_POSITION_ONLY_HIGH,
        max_episode_length=200,
        reward_per_step=1.0 / 200.0,
        noise_sigma=0.3,
    ),
}


OWNED_POPGYM_CARTPOLE_ENV_IDS = tuple(env_id for env_id in CARTPOLE_VARIANTS if env_id.startswith("popgym-"))


def is_owned_cartpole_env(env_id: str) -> bool:
    return env_id in CARTPOLE_VARIANTS


def is_owned_popgym_cartpole_env(env_id: str) -> bool:
    return env_id in OWNED_POPGYM_CARTPOLE_ENV_IDS


class NativeCartPoleTask:
    def __init__(self, *, env_id: str, num_envs: int, seed: int) -> None:
        self._variant = CARTPOLE_VARIANTS[env_id]
        self._num_envs = int(num_envs)
        self._seed = int(seed)

        self.gravity = 9.8
        self.masscart = 1.0
        self.masspole = 0.1
        self.total_mass = self.masspole + self.masscart
        self.length = 0.5
        self.polemass_length = self.masspole * self.length
        self.force_mag = 10.0
        self.tau = 0.02
        self.theta_threshold_radians = 12 * 2 * math.pi / 360
        self.x_threshold = 2.4
        self._reset_low = -0.05
        self._reset_high = 0.05

        high = np.asarray(self._variant.observation_high, dtype=np.float32)
        self.observation_space = _BOX(low=-high, high=high, dtype=np.float32)
        self.action_space = _DISCRETE(2)

        self._state = np.zeros((self._num_envs, 4), dtype=np.float64)
        self._steps = np.zeros(self._num_envs, dtype=np.int32)
        self._rngs: list[np.random.Generator] = []
        self.reseed(seed)

    def reseed(self, seed: int) -> None:
        self._seed = int(seed)
        self._rngs = [np.random.default_rng(self._seed + slot) for slot in range(self._num_envs)]

    def _project_observations(self, states: np.ndarray, *, slot_ids: np.ndarray, reset: bool) -> np.ndarray:
        indices = (
            self._variant.reset_indices
            if reset and self._variant.reset_indices is not None
            else (self._variant.observation_indices)
        )
        observations = np.asarray(states[:, list(indices)], dtype=np.float32)
        if self._variant.noise_sigma is None:
            return observations

        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            noise = (
                self._rngs[slot_id]
                .normal(
                    0.0,
                    self._variant.noise_sigma,
                    size=observations.shape[1],
                )
                .astype(np.float32)
            )
            observations[local_idx] = np.clip(
                observations[local_idx] + noise,
                self.observation_space.low,
                self.observation_space.high,
            )
        return observations

    def reset(self, slot_ids: np.ndarray) -> np.ndarray:
        reset_states = np.empty((slot_ids.size, 4), dtype=np.float64)
        for local_idx, slot_id in enumerate(slot_ids.tolist()):
            reset_states[local_idx] = self._rngs[slot_id].uniform(
                low=self._reset_low,
                high=self._reset_high,
                size=(4,),
            )
            self._steps[slot_id] = 0

        self._state[slot_ids] = reset_states
        return self._project_observations(reset_states, slot_ids=slot_ids, reset=True)

    def step(self, slot_ids: np.ndarray, actions: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        state = self._state[slot_ids]
        x = state[:, 0]
        x_dot = state[:, 1]
        theta = state[:, 2]
        theta_dot = state[:, 3]

        force = np.where(actions == 1, self.force_mag, -self.force_mag)
        costheta = np.cos(theta)
        sintheta = np.sin(theta)
        temp = (force + self.polemass_length * np.square(theta_dot) * sintheta) / self.total_mass
        thetaacc = (self.gravity * sintheta - costheta * temp) / (
            self.length * (4.0 / 3.0 - self.masspole * np.square(costheta) / self.total_mass)
        )
        xacc = temp - self.polemass_length * thetaacc * costheta / self.total_mass

        next_state = np.empty_like(state)
        next_state[:, 0] = x + self.tau * x_dot
        next_state[:, 1] = x_dot + self.tau * xacc
        next_state[:, 2] = theta + self.tau * theta_dot
        next_state[:, 3] = theta_dot + self.tau * thetaacc
        self._state[slot_ids] = next_state

        self._steps[slot_ids] += 1
        terminated = (
            (next_state[:, 0] < -self.x_threshold)
            | (next_state[:, 0] > self.x_threshold)
            | (next_state[:, 2] < -self.theta_threshold_radians)
            | (next_state[:, 2] > self.theta_threshold_radians)
        )
        truncated = self._steps[slot_ids] >= self._variant.max_episode_length
        rewards = np.full(slot_ids.size, self._variant.reward_per_step, dtype=np.float32)
        observations = self._project_observations(next_state, slot_ids=slot_ids, reset=False)
        return observations, rewards, terminated, truncated

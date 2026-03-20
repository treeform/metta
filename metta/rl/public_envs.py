from __future__ import annotations

import importlib
import sys
from typing import Any, Literal

import gymnasium as gym
import numpy as np

OVERCOOKED_ACTION_NAMES = ("up", "down", "right", "left", "stay", "interact")


def make_meltingpot_parallel_env(
    *,
    substrate_name: str,
    max_cycles: int = 1000,
    render_mode: str | None = None,
):
    try:
        MeltingPotCompatibilityV0 = importlib.import_module("shimmy").MeltingPotCompatibilityV0
    except ImportError as exc:
        message = (
            "Melting Pot support requires Shimmy plus dm-meltingpot. "
            "Install the optional public env dependencies and complete the Melting Pot install instructions."
        )
        if sys.version_info >= (3, 12):
            message = (
                f"{message} "
                "Note: stable dm-meltingpot builds currently do not resolve on CPython 3.12 in this environment."
            )
        raise ImportError(message) from exc

    return MeltingPotCompatibilityV0(
        substrate_name=substrate_name,
        max_cycles=max_cycles,
        render_mode=render_mode,
    )


def make_popgym_env(
    *,
    env_id: str,
    antialias: bool = False,
    previous_action: bool = False,
    discrete_action: bool = False,
    disable_env_checker: bool = True,
    **kwargs,
):
    try:
        importlib.import_module("popgym")
    except ImportError as exc:
        raise ImportError("POPGym support requires popgym. Install the optional public env dependencies.") from exc

    env = gym.make(env_id, disable_env_checker=disable_env_checker, **kwargs)
    if not (antialias or previous_action or discrete_action):
        return env

    wrappers = importlib.import_module("popgym.wrappers")
    wrapped_env = env.unwrapped
    if previous_action:
        wrapped_env = wrappers.PreviousAction(wrapped_env)
    if antialias:
        wrapped_env = wrappers.Antialias(wrapped_env)
    if discrete_action:
        wrapped_env = wrappers.DiscreteAction(wrapped_env)
    return wrapped_env


class OvercookedParallelEnv:
    metadata = {"name": "OvercookedParallelEnv", "render_modes": ["human"]}

    def __init__(
        self,
        *,
        layout_name: str = "cramped_room",
        horizon: int = 400,
        reward_mode: Literal["env", "sparse", "shaped", "combined"] = "combined",
    ) -> None:
        try:
            np.Inf = np.inf  # type: ignore[attr-defined]
            overcooked_env_module = importlib.import_module("overcooked_ai_py.mdp.overcooked_env")
            overcooked_mdp_module = importlib.import_module("overcooked_ai_py.mdp.overcooked_mdp")
        except ImportError as exc:
            raise ImportError(
                "Overcooked support requires overcooked-ai. Install the optional public env dependencies."
            ) from exc

        self._action_enum = overcooked_mdp_module.Action
        self._reward_mode = reward_mode
        self._horizon = int(horizon)
        self._mdp = overcooked_mdp_module.OvercookedGridworld.from_layout_name(layout_name)
        self._env = overcooked_env_module.OvercookedEnv.from_mdp(self._mdp, horizon=self._horizon, info_level=0)

        self.possible_agents = [f"player_{idx}" for idx in range(2)]
        self.agents = list(self.possible_agents)
        self.render_mode: str | None = None

        sample_obs = self._encode_observations(self._env.state)[self.possible_agents[0]]
        self._observation_space = gym.spaces.Box(
            low=0.0,
            high=1.0,
            shape=sample_obs.shape,
            dtype=np.float32,
        )
        self._action_space = gym.spaces.Discrete(len(self._action_enum.ALL_ACTIONS))

    def reset(
        self,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[dict[str, np.ndarray], dict[str, dict[str, Any]]]:
        del options
        if seed is not None:
            np.random.seed(seed)
        self._env.reset()
        self.agents = list(self.possible_agents)
        observations = self._encode_observations(self._env.state)
        infos = {agent: {} for agent in self.possible_agents}
        return observations, infos

    def step(
        self,
        actions: dict[str, int],
    ) -> tuple[
        dict[str, np.ndarray],
        dict[str, float],
        dict[str, bool],
        dict[str, bool],
        dict[str, dict[str, Any]],
    ]:
        joint_action = tuple(self._action_enum.ALL_ACTIONS[int(actions[agent])] for agent in self.possible_agents)
        state, env_reward, done, info = self._env.step(joint_action)
        observations = self._encode_observations(state)
        rewards = self._reward_dict(env_reward, info)
        terminations = {agent: False for agent in self.possible_agents}
        truncations = {agent: bool(done) for agent in self.possible_agents}
        infos = {
            agent: {
                "sparse_reward": float(info["sparse_r_by_agent"][idx]),
                "shaped_reward": float(info["shaped_r_by_agent"][idx]),
            }
            for idx, agent in enumerate(self.possible_agents)
        }
        self.agents = [] if done else list(self.possible_agents)
        return observations, rewards, terminations, truncations, infos

    def observation_space(self, agent: str) -> gym.Space[Any]:
        del agent
        return self._observation_space

    def action_space(self, agent: str) -> gym.Space[Any]:
        del agent
        return self._action_space

    def render(self) -> None:
        return None

    def close(self) -> None:
        return None

    def _encode_observations(self, state: Any) -> dict[str, np.ndarray]:
        encoded = self._mdp.lossless_state_encoding(state, horizon=self._horizon)
        return {agent: np.asarray(encoded[idx], dtype=np.float32) for idx, agent in enumerate(self.possible_agents)}

    def _reward_dict(self, env_reward: float, info: dict[str, Any]) -> dict[str, float]:
        sparse = [float(value) for value in info["sparse_r_by_agent"]]
        shaped = [float(value) for value in info["shaped_r_by_agent"]]
        rewards: list[float]
        if self._reward_mode == "env":
            rewards = [float(env_reward)] * len(self.possible_agents)
        elif self._reward_mode == "sparse":
            rewards = sparse
        elif self._reward_mode == "shaped":
            rewards = shaped
        else:
            rewards = [sparse[idx] + shaped[idx] for idx in range(len(self.possible_agents))]
        return {agent: rewards[idx] for idx, agent in enumerate(self.possible_agents)}


def make_overcooked_parallel_env(
    *,
    layout_name: str = "cramped_room",
    horizon: int = 400,
    reward_mode: Literal["env", "sparse", "shaped", "combined"] = "combined",
) -> OvercookedParallelEnv:
    return OvercookedParallelEnv(
        layout_name=layout_name,
        horizon=horizon,
        reward_mode=reward_mode,
    )


__all__ = [
    "OVERCOOKED_ACTION_NAMES",
    "OvercookedParallelEnv",
    "make_meltingpot_parallel_env",
    "make_overcooked_parallel_env",
    "make_popgym_env",
]

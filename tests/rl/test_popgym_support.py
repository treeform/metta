from __future__ import annotations

import importlib
from contextlib import closing

import gymnasium as gym
import numpy as np
import pytest
from external_envs.popgym import make_cartpole_puffer_env, make_popgym_puffer_env

from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env


def _flatten_observation(space: gym.Space, observation: object) -> np.ndarray:
    return np.asarray(gym.spaces.utils.flatten(space, observation), dtype=np.float32)


def _make_upstream_popgym_env(
    env_id: str,
    *,
    antialias: bool = False,
    previous_action: bool = False,
    discrete_action: bool = False,
) -> gym.Env:
    pytest.importorskip("popgym")
    wrappers = importlib.import_module("popgym.wrappers")

    env = gym.make(env_id, disable_env_checker=True)
    if previous_action:
        env = wrappers.PreviousAction(env)
    if antialias:
        env = wrappers.Antialias(env)
    if discrete_action:
        env = wrappers.DiscreteAction(env)
    return env


@pytest.mark.parametrize(
    ("env_id", "kwargs", "actions"),
    [
        ("popgym-PositionOnlyCartPoleEasy-v0", {}, [0, 1, 0, 1]),
        ("popgym-AutoencodeEasy-v0", {}, [0, 1, 2, 3]),
        ("popgym-BattleshipEasy-v0", {"previous_action": True, "discrete_action": True}, [0, 17, 5, 63]),
        ("popgym-ConcentrationEasy-v0", {}, [0, 1, 2, 3]),
        ("popgym-CountRecallEasy-v0", {}, [0, 1, 2, 3]),
        ("popgym-HigherLowerEasy-v0", {"antialias": True}, [0, 1, 0, 1]),
        ("popgym-MineSweeperEasy-v0", {"discrete_action": True}, [0, 5, 10, 15]),
        ("popgym-MultiarmedBanditEasy-v0", {}, [0, 1, 2, 3]),
        ("popgym-RepeatFirstEasy-v0", {}, [0, 1, 2, 3]),
        ("popgym-RepeatPreviousEasy-v0", {}, [0, 1, 2, 3, 0]),
    ],
)
def test_native_popgym_env_matches_upstream_rollout(
    env_id: str,
    kwargs: dict[str, bool],
    actions: list[int],
) -> None:
    with closing(make_popgym_puffer_env(env_id=env_id, num_envs=1, seed=7, **kwargs)) as native_env:
        with closing(_make_upstream_popgym_env(env_id, **kwargs)) as upstream_env:
            native_obs, native_info = native_env.reset(seed=7)
            upstream_obs, _upstream_info = upstream_env.reset(seed=7)

            assert native_info == []
            np.testing.assert_allclose(
                native_obs[0],
                _flatten_observation(upstream_env.observation_space, upstream_obs),
            )

            for action in actions:
                native_step = native_env.step(np.asarray([action], dtype=np.int64))
                upstream_step = upstream_env.step(action)

                np.testing.assert_allclose(
                    native_step[0][0],
                    _flatten_observation(upstream_env.observation_space, upstream_step[0]),
                )
                assert native_step[1][0] == pytest.approx(upstream_step[1])
                assert bool(native_step[2][0]) is upstream_step[2]
                assert bool(native_step[3][0]) is upstream_step[3]
                if upstream_step[2] or upstream_step[3]:
                    break


def test_native_regular_cartpole_matches_upstream_rollout() -> None:
    with closing(make_cartpole_puffer_env(num_envs=1, seed=7)) as native_env:
        with closing(gym.make("CartPole-v1")) as upstream_env:
            native_obs, native_info = native_env.reset(seed=7)
            upstream_obs, upstream_info = upstream_env.reset(seed=7)

            assert native_info == []
            assert upstream_info == {}
            np.testing.assert_allclose(native_obs[0], upstream_obs)

            for action in [0, 1, 0, 1]:
                native_step = native_env.step(np.asarray([action], dtype=np.int64))
                upstream_step = upstream_env.step(action)

                np.testing.assert_allclose(native_step[0][0], upstream_step[0])
                assert native_step[1][0] == pytest.approx(upstream_step[1])
                assert bool(native_step[2][0]) is upstream_step[2]
                assert bool(native_step[3][0]) is upstream_step[3]
                if upstream_step[2] or upstream_step[3]:
                    break


def test_native_popgym_builds_without_upstream_popgym() -> None:
    with closing(make_popgym_puffer_env(env_id="popgym-CountRecallEasy-v0", num_envs=1, seed=0)) as env:
        observations, _info = env.reset(seed=0)
        assert observations.shape == (1, 4)


def test_native_popgym_cartpole_auto_resets_done_slots_before_next_action() -> None:
    with closing(make_popgym_puffer_env(env_id="popgym-PositionOnlyCartPoleEasy-v0", num_envs=1, seed=0)) as env:
        env.reset(seed=0)
        env._task._state[0] = np.array([2.5, 0.0, 0.0, 0.0], dtype=np.float64)
        terminated_step = env.step(np.asarray([0], dtype=np.int64))

        assert bool(terminated_step[2][0]) is True
        assert terminated_step[1][0] == pytest.approx(1.0 / 200.0)

        reset_step = env.step(np.asarray([1], dtype=np.int64))

        assert reset_step[1][0] == pytest.approx(0.0)
        assert bool(reset_step[2][0]) is False
        assert bool(reset_step[3][0]) is False


def test_popgym_discrete_action_wrapper_converts_multidiscrete_actions() -> None:
    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path="external_envs.popgym.make_popgym_puffer_env",
            kwargs={"env_id": "popgym-BattleshipEasy-v0", "previous_action": True, "discrete_action": True},
        )
    )

    assert int(env_info.single_action_space.n) == 64
    assert env_info.policy_env_info.observation_kind == "box"


def test_popgym_count_recall_action_space_wrapper_exposes_full_count_domain() -> None:
    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="native_puffer",
            factory_path="external_envs.popgym.make_popgym_puffer_env",
            kwargs={"env_id": "popgym-CountRecallEasy-v0", "count_recall_fix_action_space": True},
        )
    )

    assert int(env_info.single_action_space.n) == 27


def test_popgym_count_recall_reward_wrapper_restores_error_clamp_shaping() -> None:
    with closing(
        make_popgym_puffer_env(
            env_id="popgym-CountRecallEasy-v0",
            num_envs=1,
            seed=0,
            count_recall_fix_action_space=True,
            count_recall_error_clamp=2.0,
        )
    ) as env:
        env.reset(seed=0)
        prev_query = int(env._task._current_query[0])
        prev_count = int(env._task._counts[0, prev_query])

        _obs, rewards, terminals, truncations, infos = env.step(np.asarray([prev_count + 1], dtype=np.int64))

        assert rewards[0] == pytest.approx(0.0)
        assert bool(terminals[0]) is False
        assert bool(truncations[0]) is False
        assert infos == []

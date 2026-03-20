from __future__ import annotations

import pytest

from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env
from metta.rl.public_envs import make_popgym_env


def test_make_popgym_env_builds_registered_env() -> None:
    pytest.importorskip("popgym")

    env = make_popgym_env(env_id="popgym-CountRecallEasy-v0")
    try:
        obs, _info = env.reset(seed=0)
        assert obs is not None
    finally:
        env.close()


def test_popgym_discrete_action_wrapper_converts_multidiscrete_actions() -> None:
    pytest.importorskip("popgym")

    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="gymnasium",
            factory_path="metta.rl.public_envs.make_popgym_env",
            kwargs={"env_id": "popgym-BattleshipEasy-v0", "discrete_action": True},
            observation_adapter="flatten",
        )
    )

    assert int(env_info.single_action_space.n) == 64
    assert env_info.policy_env_info.observation_kind == "box"

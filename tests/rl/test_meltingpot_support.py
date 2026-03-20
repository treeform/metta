from __future__ import annotations

import pytest

from metta.rl.external import ExternalEnvironmentConfig, inspect_external_env


def test_meltingpot_external_env_inspection() -> None:
    pytest.importorskip("meltingpot")

    env_info = inspect_external_env(
        ExternalEnvironmentConfig(
            api="pettingzoo_parallel",
            factory_path="metta.rl.public_envs.make_meltingpot_parallel_env",
            kwargs={"substrate_name": "prisoners_dilemma_in_the_matrix__arena"},
            observation_adapter="flatten",
        )
    )

    assert env_info.num_agents > 1
    assert env_info.single_action_space.__class__.__name__ == "Discrete"
    assert env_info.policy_env_info.observation_kind == "box"

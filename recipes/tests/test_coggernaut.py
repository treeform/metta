from __future__ import annotations

import metta.rl.curriculum as cc
from recipes.experiment import coggernaut


def test_coggernaut_applies_role_ids_to_curriculum_leaf_envs() -> None:
    tool = coggernaut.build_two_policy_role_train_tool()
    envs = []

    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    for env in envs:
        assert "role_id" in env.game.resource_names
        assert "inv:own:role_id" in env.game.obs.global_obs.obs
        assert [agent.inventory.initial["role_id"] for agent in env.game.agents] == [0, 0, 0, 0, 1, 1, 2, 2]

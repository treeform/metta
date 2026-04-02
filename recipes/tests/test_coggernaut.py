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


def test_train_two_policy_miner_aligner_matches_two_policy_shape() -> None:
    tool = coggernaut.train_two_policy_miner_aligner()

    assert set(tool.policy_assets) == {"miner_policy", "aligner_policy"}
    assert [slice_cfg.name for slice_cfg in tool.trajectory_isolation.slices] == ["miner_slice", "aligner_slice"]
    assert [slice_cfg.agent_range for slice_cfg in tool.trajectory_isolation.slices] == [(0, 4), (4, 8)]
    assert tool.trainer.optimizer.learning_rate == 0.00737503357231617
    assert tool.trainer.optimizer.momentum == 0.9
    assert tool.trainer.optimizer.weight_decay == 0.01
    assert tool.trainer.optimizer.eps == 5.0833278919526e-07
    assert tool.trainer.optimizer.warmup_steps == 1000

    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    for env in envs:
        assert [agent.inventory.initial["role_id"] for agent in env.game.agents] == [0, 0, 0, 0, 1, 1, 1, 1]
        assert env.game.actions.change_vibe.enabled is False

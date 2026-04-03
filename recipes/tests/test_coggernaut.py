from __future__ import annotations

import metta.rl.curriculum as cc
from metta.app_backend.tournament.referees.envs import get_game
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from recipes.experiment import coggernaut


def test_coggernaut_applies_role_vibes_to_curriculum_leaf_envs() -> None:
    tool = coggernaut.build_role_train_tool()
    envs = []
    season_pei = PolicyEnvInterface.from_mg_cfg(get_game("cogsguard_machina_1_8agents").generate(seed=0))
    season_feature_names = [feature.name for feature in season_pei.obs_features]

    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    for env in envs:
        assert "role_id" not in env.game.resource_names
        assert "inv:own:role_id" not in env.game.obs.global_obs.obs
        assert all("role_id" not in agent.inventory.initial for agent in env.game.agents)
        assert env.game.actions.change_vibe.enabled is False
        vibe_names = env.game.vibe_names
        expected_vibes = [
            vibe_names.index("miner"),
            vibe_names.index("aligner"),
            vibe_names.index("scrambler"),
            vibe_names.index("miner"),
            vibe_names.index("aligner"),
            vibe_names.index("scrambler"),
            vibe_names.index("miner"),
            vibe_names.index("aligner"),
        ]
        assert [agent.vibe for agent in env.game.agents] == expected_vibes
        pei = PolicyEnvInterface.from_mg_cfg(env)
        assert [feature.name for feature in pei.obs_features] == season_feature_names


def test_train_two_policy_miner_aligner_matches_two_role_shape() -> None:
    tool = coggernaut.train_two_policy_miner_aligner()

    assert set(tool.policy_assets) == {"miner_policy", "aligner_policy"}
    assert [slice_cfg.name for slice_cfg in tool.trajectory_isolation.slices] == ["miner_slice", "aligner_slice"]
    assert [slice_cfg.agent_indices for slice_cfg in tool.trajectory_isolation.slices] == [
        (0, 2, 4, 6),
        (1, 3, 5, 7),
    ]
    assert tool.trainer.optimizer.learning_rate == 0.00737503357231617
    assert tool.trainer.optimizer.momentum == 0.9
    assert tool.trainer.optimizer.weight_decay == 0.01
    assert tool.trainer.optimizer.eps == 5.0833278919526e-07
    assert tool.trainer.optimizer.warmup_steps == 1000

    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    for env in envs:
        assert all("role_id" not in agent.inventory.initial for agent in env.game.agents)
        assert env.game.actions.change_vibe.enabled is False
        vibe_names = env.game.vibe_names
        expected_vibes = [vibe_names.index("miner"), vibe_names.index("aligner")] * 4
        assert [agent.vibe for agent in env.game.agents] == expected_vibes

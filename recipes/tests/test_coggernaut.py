from __future__ import annotations

import pytest

import metta.rl.curriculum as cc
from cogames.games.cogs_vs_clips.game.clips import clips_ship_map_names_in_map_config
from metta.app_backend.tournament.referees.envs import get_game
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from recipes.experiment import coggernaut
from recipes.experiment import cogsguard_coggerbro as coggerbro


def test_role_wrappers_strip_stale_vibe_actor_loss() -> None:
    for tool in (coggernaut.train(), coggernaut.train_two_policy_miner_aligner(), coggerbro.train()):
        assert not tool.trainer.losses.has_loss("ppo_vibe_actor")
        assert all("ppo_vibe_actor" not in slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices)


def test_coggernaut_strips_role_conditional_before_delegating_to_cogsguard_train(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_cg_train = coggernaut._cg_train
    captured_variants: list[str] | None = None

    def wrapped_cg_train(*args: object, **kwargs: object):
        nonlocal captured_variants
        variants = kwargs.get("variants")
        captured_variants = list(variants) if isinstance(variants, list) else None
        return original_cg_train(*args, **kwargs)

    monkeypatch.setattr(coggernaut, "_cg_train", wrapped_cg_train)

    coggernaut.build_role_train_tool(variants=("milestones", "role_conditional"))

    assert captured_variants == ["milestones", "no_vibes"]


def test_coggerbro_strips_role_conditional_before_delegating_to_cogsguard_train(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_cg_train = coggerbro._cg_train
    captured_variants: list[str] | None = None

    def wrapped_cg_train(*args: object, **kwargs: object):
        nonlocal captured_variants
        variants = kwargs.get("variants")
        captured_variants = list(variants) if isinstance(variants, list) else None
        return original_cg_train(*args, **kwargs)

    monkeypatch.setattr(coggerbro, "_cg_train", wrapped_cg_train)

    coggerbro.train(variants=("milestones", "role_conditional"))

    assert captured_variants == ["milestones", "no_vibes"]


def test_coggernaut_play_preserves_json_string_variant_parsing() -> None:
    tool = coggernaut.play(variants='["no_objective","no_clips"]')

    assert not clips_ship_map_names_in_map_config(tool.sim.env.game.map_builder)
    assert tool.sim.env.game.actions.change_vibe.enabled is False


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


def test_coggernaut_slice_configs_define_role_assignment() -> None:
    tool = coggernaut.build_role_train_tool(
        slice_configs=(
            ("aligner_slice", (0, 3, 6), "aligner_policy", "aligner"),
            ("miner_slice", (1, 4, 7), "miner_policy", "miner"),
            ("scrambler_slice", (2, 5), "scrambler_policy", "scrambler"),
        )
    )
    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    vibe_names = envs[0].game.vibe_names
    expected_vibes = [
        vibe_names.index("aligner"),
        vibe_names.index("miner"),
        vibe_names.index("scrambler"),
        vibe_names.index("aligner"),
        vibe_names.index("miner"),
        vibe_names.index("scrambler"),
        vibe_names.index("aligner"),
        vibe_names.index("miner"),
    ]
    assert envs[0].game.actions.change_vibe.vibes == []
    assert [agent.vibe for agent in envs[0].game.agents] == expected_vibes


def test_coggernaut_defaults_expand_global_modulo_slices_for_nonstandard_num_agents() -> None:
    tool = coggernaut.build_role_train_tool(num_agents=11)
    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert [slice_cfg.agent_indices for slice_cfg in tool.trajectory_isolation.slices] == [
        (0, 3, 6, 9),
        (1, 4, 7, 10),
        (2, 5, 8),
    ]
    assert envs
    vibe_names = envs[0].game.vibe_names
    expected_vibes = [
        vibe_names.index("miner"),
        vibe_names.index("aligner"),
        vibe_names.index("scrambler"),
        vibe_names.index("miner"),
        vibe_names.index("aligner"),
        vibe_names.index("scrambler"),
        vibe_names.index("miner"),
        vibe_names.index("aligner"),
        vibe_names.index("scrambler"),
        vibe_names.index("miner"),
        vibe_names.index("aligner"),
    ]
    assert [agent.vibe for agent in envs[0].game.agents] == expected_vibes


def test_coggernaut_train_evaluator_matches_fixed_role_surface() -> None:
    tool = coggernaut.train()
    eval_env = tool.evaluator.simulations[0].env

    vibe_names = eval_env.game.vibe_names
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
    assert eval_env.game.actions.change_vibe.enabled is False
    assert eval_env.game.actions.change_vibe.vibes == []
    assert [agent.vibe for agent in eval_env.game.agents] == expected_vibes
    assert "miner_gained" in eval_env.game.agents[0].rewards
    assert "aligner_gained" in eval_env.game.agents[1].rewards
    assert "scrambler_gained" in eval_env.game.agents[2].rewards


def test_coggerbro_train_evaluator_matches_fixed_role_surface() -> None:
    tool = coggerbro.train()
    eval_env = tool.evaluator.simulations[0].env

    vibe_names = eval_env.game.vibe_names
    expected_vibes = [vibe_names.index("miner"), vibe_names.index("aligner")] * 4
    assert eval_env.game.actions.change_vibe.enabled is False
    assert eval_env.game.actions.change_vibe.vibes == []
    assert [agent.vibe for agent in eval_env.game.agents] == expected_vibes
    assert "miner_gained" in eval_env.game.agents[0].rewards
    assert "aligner_gained" in eval_env.game.agents[1].rewards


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
        assert env.game.actions.change_vibe.vibes == []
        vibe_names = env.game.vibe_names
        expected_vibes = [vibe_names.index("miner"), vibe_names.index("aligner")] * 4
        assert [agent.vibe for agent in env.game.agents] == expected_vibes

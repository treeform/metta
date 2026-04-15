from __future__ import annotations

import pytest
from cortex.config import RoutedAdapterConfig

import metta.rl.curriculum as cc
from cogames.games.cogs_vs_clips.game.clips import clips_ship_map_names_in_map_config
from metta.agent.policies.cnn_shared_critic import CnnSharedCriticConfig
from metta.agent.policies.default import DefaultPolicyConfig
from metta.app_backend.tournament.referees.envs import get_game
from metta.rl.training.teacher import TeacherConfig
from mettagrid.config.obs_config import ObsConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface
from recipes.experiment import cogsguard
from recipes.experiment import cogsguard_marlbro as marlbro
from recipes.experiment.cogsguard_roles import apply_role_surface


def _role_vibes(env, role_names: tuple[str, ...]) -> list[int]:
    vibe_id_by_name = {name: idx for idx, name in enumerate(env.game.vibe_names)}
    return [vibe_id_by_name[role_name] for role_name in role_names]


_DEFAULT_INTERLEAVED_ROLE_NAMES = ("miner", "aligner", "scrambler", "miner", "aligner", "scrambler", "miner", "aligner")
_EQUAL_WIDTH_ROLE_NAMES = ("miner", "aligner", "scrambler", "scout", "miner", "aligner", "scrambler", "scout")


def _default_interleaved_routed_slice_configs() -> tuple[marlbro.MarlbroSliceConfig, ...]:
    return (
        marlbro.MarlbroSliceConfig(
            name="miner_slice",
            agent_indices=(0, 3, 6),
            policy_name="miner_policy",
            loss_suffix="miner",
            route_slot_ids=(0, 3, 6),
        ),
        marlbro.MarlbroSliceConfig(
            name="aligner_slice",
            agent_indices=(1, 4, 7),
            policy_name="aligner_policy",
            loss_suffix="aligner",
            route_slot_ids=(1, 4, 7),
        ),
        marlbro.MarlbroSliceConfig(
            name="scrambler_slice",
            agent_indices=(2, 5),
            policy_name="scrambler_policy",
            loss_suffix="scrambler",
            route_slot_ids=(2, 5),
        ),
    )


def _equal_width_shared_policy_slice_configs() -> tuple[marlbro.MarlbroSliceConfig, ...]:
    return (
        marlbro.MarlbroSliceConfig(
            name="miner_slice",
            agent_indices=(0, 4),
            policy_name="shared_policy",
            loss_suffix="miner",
            route_slot_ids=(0, 4),
        ),
        marlbro.MarlbroSliceConfig(
            name="aligner_slice",
            agent_indices=(1, 5),
            policy_name="shared_policy",
            loss_suffix="aligner",
            route_slot_ids=(1, 5),
        ),
        marlbro.MarlbroSliceConfig(
            name="scrambler_slice",
            agent_indices=(2, 6),
            policy_name="shared_policy",
            loss_suffix="scrambler",
            route_slot_ids=(2, 6),
        ),
        marlbro.MarlbroSliceConfig(
            name="scout_slice",
            agent_indices=(3, 7),
            policy_name="shared_policy",
            loss_suffix="scout",
            route_slot_ids=(3, 7),
        ),
    )


def test_marlbro_route_slot_ids_support_shared_policy_for_equal_width_custom_slices() -> None:
    architecture = DefaultPolicyConfig(cortex_routed_adapter=RoutedAdapterConfig(num_slots=8, rank=2))
    tool = marlbro.build_two_policy_role_train_tool(
        policy_architecture=architecture,
        slice_configs=_equal_width_shared_policy_slice_configs(),
    )

    assert set(tool.policy_assets) == {"shared_policy"}
    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["miner_slice"].route_slot_ids == (0, 4)
    assert slices["aligner_slice"].route_slot_ids == (1, 5)
    assert slices["scrambler_slice"].route_slot_ids == (2, 6)
    assert slices["scout_slice"].route_slot_ids == (3, 7)


def test_marlbro_routed_adapter_param_enables_default_architecture() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        routed_adapter={"enabled": True},
        slice_configs=_default_interleaved_routed_slice_configs(),
    )

    for policy_name in ("miner_policy", "aligner_policy", "scrambler_policy"):
        architecture = tool.policy_assets[policy_name].architecture
        assert isinstance(architecture, CnnSharedCriticConfig)
        assert architecture.cortex_routed_adapter is not None
        assert architecture.cortex_routed_adapter.enabled
        assert architecture.cortex_routed_adapter.num_slots == 8


def test_marlbro_train_keeps_separate_policies_with_routed_adapter_when_widths_differ() -> None:
    tool = marlbro.train(routed_adapter={"enabled": True})

    assert set(tool.policy_assets) == {"miner_policy", "aligner_policy", "scrambler_policy"}
    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["miner_slice"].policies == ["miner_policy"]
    assert slices["aligner_slice"].policies == ["aligner_policy"]
    assert slices["scrambler_slice"].policies == ["scrambler_policy"]
    assert slices["miner_slice"].route_slot_ids is None
    assert slices["aligner_slice"].route_slot_ids is None
    assert slices["scrambler_slice"].route_slot_ids is None
    for policy_name in ("miner_policy", "aligner_policy", "scrambler_policy"):
        architecture = tool.policy_assets[policy_name].architecture
        assert isinstance(architecture, CnnSharedCriticConfig)
        assert architecture.cortex_routed_adapter is not None
        assert architecture.cortex_routed_adapter.enabled
        assert architecture.cortex_routed_adapter.num_slots == 8


def test_marlbro_slice_configs_apply_custom_loss_and_advantage_settings() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        slice_configs=(
            marlbro.MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=(0, 3, 6),
                policy_name="miner_policy",
                loss_suffix="miner",
                advantage={"gae_lambda": 0.91},
                actor_loss={"clip_coef": 0.24, "ent_coef": 0.015},
                critic_loss={"vf_coef": 0.43},
            ),
            marlbro.MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=(1, 4, 7),
                policy_name="aligner_policy",
                loss_suffix="aligner",
                advantage={"gae_lambda": 0.94},
                actor_loss={"clip_coef": 0.18, "ent_coef": 0.003},
                critic_loss={"vf_coef": 0.7},
            ),
            marlbro.MarlbroSliceConfig(
                name="scrambler_slice",
                agent_indices=(2, 5),
                policy_name="scrambler_policy",
                loss_suffix="scrambler",
                advantage={"gae_lambda": 0.89},
                actor_loss={"clip_coef": 0.11, "ent_coef": 0.009},
                critic_loss={"vf_coef": 0.61},
            ),
        )
    )

    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["miner_slice"].advantage.gae_lambda == pytest.approx(0.91)
    assert slices["aligner_slice"].advantage.gae_lambda == pytest.approx(0.94)
    assert slices["scrambler_slice"].advantage.gae_lambda == pytest.approx(0.89)
    assert tool.trainer.losses.losses["ppo_actor_miner"].clip_coef == pytest.approx(0.24)
    assert tool.trainer.losses.losses["ppo_actor_miner"].ent_coef == pytest.approx(0.015)
    assert tool.trainer.losses.losses["ppo_critic_miner"].vf_coef == pytest.approx(0.43)
    assert tool.trainer.losses.losses["ppo_actor_aligner"].clip_coef == pytest.approx(0.18)
    assert tool.trainer.losses.losses["ppo_actor_aligner"].ent_coef == pytest.approx(0.003)
    assert tool.trainer.losses.losses["ppo_critic_aligner"].vf_coef == pytest.approx(0.7)
    assert tool.trainer.losses.losses["ppo_actor_scrambler"].clip_coef == pytest.approx(0.11)
    assert tool.trainer.losses.losses["ppo_actor_scrambler"].ent_coef == pytest.approx(0.009)
    assert tool.trainer.losses.losses["ppo_critic_scrambler"].vf_coef == pytest.approx(0.61)


def test_marlbro_train_accepts_named_slice_overrides() -> None:
    tool = marlbro.train(
        scrambler_slice={
            "advantage": {"gae_lambda": 0.87},
            "actor_loss": {"clip_coef": 0.2},
        }
    )

    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["scrambler_slice"].advantage.gae_lambda == pytest.approx(0.87)
    assert tool.trainer.losses.losses["ppo_actor_scrambler"].clip_coef == pytest.approx(0.2)


def test_marlbro_defaults_expand_global_modulo_slices_for_nonstandard_num_agents() -> None:
    tool = marlbro.train(num_agents=11)

    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["miner_slice"].agent_indices == (0, 3, 6, 9)
    assert slices["aligner_slice"].agent_indices == (1, 4, 7, 10)
    assert slices["scrambler_slice"].agent_indices == (2, 5, 8)

    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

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
    assert "miner_gained" in envs[0].game.agents[0].rewards
    assert "aligner_gained" in envs[0].game.agents[1].rewards
    assert "scrambler_gained" in envs[0].game.agents[2].rewards


def test_marlbro_strips_stale_vibe_actor_loss() -> None:
    tool = marlbro.train()

    assert not tool.trainer.losses.has_loss("ppo_vibe_actor")
    assert all("ppo_vibe_actor" not in slice_cfg.losses for slice_cfg in tool.trajectory_isolation.slices)


def test_marlbro_defaults_match_live_machina_surface() -> None:
    tool = marlbro.train()
    envs = []

    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    assert all(clips_ship_map_names_in_map_config(env.game.map_builder) for env in envs)
    assert all("no_weather" not in (env.label or "") for env in envs)
    assert all(env.game.actions.change_vibe.enabled is False for env in envs)

    eval_env = tool.evaluator.simulations[0].env
    assert eval_env is not None
    assert clips_ship_map_names_in_map_config(eval_env.game.map_builder)
    assert "no_weather" not in (eval_env.label or "")
    assert eval_env.game.actions.change_vibe.enabled is False


def test_marlbro_accepts_cli_style_semantic_heart_variants() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        variants='["milestones","no_clips",{"name":"heart","limit":3},{"name":"team_hub","initial_hearts":{"cogs":120}}]'
    )
    envs = []

    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    train_env = envs[0]
    assert {agent.inventory.limits["heart"].base for agent in train_env.game.agents} == {3}
    assert {obj.inventory.initial["heart"] for obj in train_env.game.objects.values() if obj.name == "hub"} == {120}


def test_marlbro_legacy_benchmark_train_restores_old_surface() -> None:
    tool = marlbro.legacy_benchmark_train()
    envs = []

    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    train_env = envs[0]
    assert {agent.inventory.limits["heart"].base for agent in train_env.game.agents} == {3}
    assert not clips_ship_map_names_in_map_config(train_env.game.map_builder)
    assert {obj.inventory.initial["heart"] for obj in train_env.game.objects.values() if obj.name == "hub"} == {120}
    assert train_env.game.events["day"].mutations[0].deltas == {"solar": 0}
    assert train_env.game.events["night"].mutations[0].deltas == {"solar": 0}
    assert train_env.game.actions.change_vibe.enabled is False


def test_marlbro_four_score_train_uses_even_odd_two_policy_split() -> None:
    tool = marlbro.four_score_train()

    assert set(tool.policy_assets) == {"miner_policy", "aligner_policy"}
    assert tool.training_env.forward_pass_minibatch_target_size == 32768
    assert tool.training_env.num_workers == 16
    assert tool.training_env.auto_workers is False
    assert tool.trainer.minibatch_size == 131072
    assert "env_game/cogs/aligned.junction.held" not in tool.training_env.step_info_keys
    assert "env_game/clips/aligned.junction.held" not in tool.training_env.step_info_keys
    assert tool.training_env.step_info_keys[-5:] == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        "env_game/cogs_green/aligned.junction.held",
        "env_game/cogs_yellow/aligned.junction.held",
        marlbro.four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.stats_reporter.default_zero_metrics == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        "env_game/cogs_green/aligned.junction.held",
        "env_game/cogs_yellow/aligned.junction.held",
        marlbro.four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.stats_reporter.progress_metric == "env_game/four_score/aligned.junction.held.avg"
    assert tool.stats_reporter.progress_metric_label == "held_avg"

    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["miner_slice"].agent_indices == tuple(range(0, 32, 2))
    assert slices["aligner_slice"].agent_indices == tuple(range(1, 32, 2))
    assert slices["miner_slice"].policies == ["miner_policy"]
    assert slices["aligner_slice"].policies == ["aligner_policy"]

    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    train_env = envs[0]
    assert train_env.game.num_agents == 32
    assert train_env.game.obs.num_tokens == ObsConfig().num_tokens == 500
    assert tool.evaluator.simulations[0].env.game.num_agents == 32


def test_marlbro_four_score_train_auto_generates_run_name(monkeypatch: pytest.MonkeyPatch) -> None:
    captured_prefixes: list[str] = []

    def fake_auto_run_name(*, prefix: str) -> str:
        captured_prefixes.append(prefix)
        return f"{prefix}.generated"

    monkeypatch.setattr(marlbro, "auto_run_name", fake_auto_run_name)

    tool = marlbro.four_score_train()

    assert tool.run == "fourscore_marlbro.generated"
    assert tool.policy_assets["miner_policy"].run == "fourscore_marlbro.generated.miner_policy"
    assert tool.policy_assets["aligner_policy"].run == "fourscore_marlbro.generated.aligner_policy"
    assert captured_prefixes == ["fourscore_marlbro"]


def test_marlbro_four_score_train_respects_num_teams_override() -> None:
    tool = marlbro.four_score_train(cogs_per_team=1, num_teams=2)

    assert tool.training_env.step_info_keys[-3:] == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        marlbro.four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.stats_reporter.default_zero_metrics == (
        "env_game/cogs_red/aligned.junction.held",
        "env_game/cogs_blue/aligned.junction.held",
        marlbro.four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    assert tool.evaluator.simulations[0].env.game.num_agents == 2


def test_marlbro_keeps_tournament_observation_surface() -> None:
    tool = marlbro.train()
    envs = []
    season_pei = PolicyEnvInterface.from_mg_cfg(get_game("cogsguard_machina_1_8agents").generate(seed=0))
    season_feature_names = [feature.name for feature in season_pei.obs_features]

    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    for env in envs:
        assert "role_id" not in env.game.resource_names
        assert "inv:own:role_id" not in env.game.obs.global_obs.obs
        assert env.game.actions.change_vibe.enabled is False
        assert [agent.vibe for agent in env.game.agents] == _role_vibes(env, _DEFAULT_INTERLEAVED_ROLE_NAMES)
        pei = PolicyEnvInterface.from_mg_cfg(env)
        assert any(feature.name == "agent_id" for feature in pei.obs_features)
        assert pei.vibe_action_names == []
        assert [feature.name for feature in pei.obs_features] == season_feature_names


def test_marlbro_train_evaluator_matches_agent_id_role_surface() -> None:
    tool = marlbro.train()
    eval_env = tool.evaluator.simulations[0].env

    assert eval_env.game.actions.change_vibe.enabled is False
    assert [agent.vibe for agent in eval_env.game.agents] == _role_vibes(eval_env, _DEFAULT_INTERLEAVED_ROLE_NAMES)
    assert "miner_gained" in eval_env.game.agents[0].rewards
    assert "aligner_gained" in eval_env.game.agents[1].rewards
    assert "scrambler_gained" in eval_env.game.agents[2].rewards


def test_marlbro_evaluate_applies_agent_id_role_surface() -> None:
    tool = marlbro.evaluate()
    eval_env = tool.simulations[0].env

    assert eval_env.game.actions.change_vibe.enabled is False
    assert [agent.vibe for agent in eval_env.game.agents] == _role_vibes(eval_env, _DEFAULT_INTERLEAVED_ROLE_NAMES)
    assert "miner_gained" in eval_env.game.agents[0].rewards
    assert "aligner_gained" in eval_env.game.agents[1].rewards
    assert "scrambler_gained" in eval_env.game.agents[2].rewards


def test_marlbro_evaluate_applies_agent_id_role_surface_from_slice_configs() -> None:
    tool = marlbro.evaluate(slice_configs=_equal_width_shared_policy_slice_configs())
    eval_env = tool.simulations[0].env

    assert eval_env.game.actions.change_vibe.enabled is False
    assert [agent.vibe for agent in eval_env.game.agents] == _role_vibes(eval_env, _EQUAL_WIDTH_ROLE_NAMES)
    assert "miner_gained" in eval_env.game.agents[0].rewards
    assert "aligner_gained" in eval_env.game.agents[1].rewards
    assert "scrambler_gained" in eval_env.game.agents[2].rewards
    assert "scout_gained" in eval_env.game.agents[3].rewards


def test_marlbro_play_applies_agent_id_role_surface_from_slice_configs() -> None:
    tool = marlbro.play(slice_configs=_equal_width_shared_policy_slice_configs())
    play_env = tool.sim.env

    assert play_env.game.actions.change_vibe.enabled is False
    assert [agent.vibe for agent in play_env.game.agents] == _role_vibes(play_env, _EQUAL_WIDTH_ROLE_NAMES)
    assert "miner_gained" in play_env.game.agents[0].rewards
    assert "aligner_gained" in play_env.game.agents[1].rewards
    assert "scrambler_gained" in play_env.game.agents[2].rewards
    assert "scout_gained" in play_env.game.agents[3].rewards


def test_marlbro_play_and_evaluate_expand_defaults_for_nonstandard_num_agents() -> None:
    eval_tool = marlbro.evaluate(num_agents=11)
    play_tool = marlbro.play(num_agents=11)

    for env in (eval_tool.simulations[0].env, play_tool.sim.env):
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
            vibe_names.index("scrambler"),
            vibe_names.index("miner"),
            vibe_names.index("aligner"),
        ]
        assert [agent.vibe for agent in env.game.agents] == expected_vibes
        assert "miner_gained" in env.game.agents[0].rewards
        assert "aligner_gained" in env.game.agents[1].rewards
        assert "scrambler_gained" in env.game.agents[2].rewards


def test_marlbro_train_applies_interleaved_role_rewards_by_agent_index() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        slice_configs=(
            marlbro.MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=(0, 3, 6),
                policy_name="aligner_policy",
                loss_suffix="aligner",
            ),
            marlbro.MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=(1, 4, 7),
                policy_name="miner_policy",
                loss_suffix="miner",
            ),
            marlbro.MarlbroSliceConfig(
                name="scrambler_slice",
                agent_indices=(2, 5),
                policy_name="scrambler_policy",
                loss_suffix="scrambler",
            ),
        )
    )
    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)
    train_env = envs[0]

    aligner_rewards = train_env.game.agents[0].rewards
    miner_rewards = train_env.game.agents[1].rewards
    scrambler_rewards = train_env.game.agents[2].rewards
    repeated_aligner_rewards = train_env.game.agents[3].rewards

    assert "aligner_gained" in aligner_rewards
    assert "miner_gained" in miner_rewards
    assert "scrambler_gained" in scrambler_rewards
    assert "junction_scrambled_by_agent" in scrambler_rewards
    assert "aligner_gained" in repeated_aligner_rewards


def test_marlbro_train_applies_rewards_from_slice_config_agent_indices() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        slice_configs=(
            marlbro.MarlbroSliceConfig(
                name="scrambler_slice",
                agent_indices=(0, 3, 6),
                policy_name="scrambler_policy",
                loss_suffix="scrambler",
            ),
            marlbro.MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=(1, 4, 7),
                policy_name="aligner_policy",
                loss_suffix="aligner",
            ),
            marlbro.MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=(2, 5),
                policy_name="miner_policy",
                loss_suffix="miner",
            ),
        )
    )
    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)
    train_env = envs[0]

    assert "scrambler_gained" in train_env.game.agents[0].rewards
    assert "aligner_gained" in train_env.game.agents[1].rewards
    assert "miner_gained" in train_env.game.agents[2].rewards


def test_marlbro_train_uses_role_vibes_with_custom_slice_rewards() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        slice_configs=(
            marlbro.MarlbroSliceConfig(
                name="scrambler_slice",
                agent_indices=(0, 3, 6),
                policy_name="scrambler_policy",
                loss_suffix="scrambler",
            ),
            marlbro.MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=(1, 4, 7),
                policy_name="aligner_policy",
                loss_suffix="aligner",
            ),
            marlbro.MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=(2, 5),
                policy_name="miner_policy",
                loss_suffix="miner",
            ),
        )
    )
    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)
    train_env = envs[0]

    assert train_env.game.actions.change_vibe.enabled is False
    assert [agent.vibe for agent in train_env.game.agents] == _role_vibes(
        train_env,
        ("scrambler", "aligner", "miner", "scrambler", "aligner", "miner", "scrambler", "aligner"),
    )
    assert "scrambler_gained" in train_env.game.agents[0].rewards
    assert "aligner_gained" in train_env.game.agents[1].rewards
    assert "miner_gained" in train_env.game.agents[2].rewards


def test_marlbro_custom_curriculum_rewrites_forced_role_vibes_to_slice_roles() -> None:
    curriculum = cogsguard.make_curriculum(variants=("milestones", "forced_role_vibes"))
    tool = marlbro.build_two_policy_role_train_tool(curriculum=curriculum)
    envs = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)
    train_env = envs[0]

    assert train_env.game.actions.change_vibe.enabled is False
    assert train_env.game.actions.change_vibe.vibes == []
    assert [agent.vibe for agent in train_env.game.agents] == _role_vibes(train_env, _DEFAULT_INTERLEAVED_ROLE_NAMES)
    assert "scrambler_gained" in train_env.game.agents[2].rewards


def test_apply_role_surface_handles_missing_label() -> None:
    env = cogsguard.make_env(num_agents=8, max_steps=100)
    env.label = None

    apply_role_surface(env, _DEFAULT_INTERLEAVED_ROLE_NAMES)

    assert env.label == ".role_conditional"


def test_marlbro_strips_role_conditional_before_delegating_to_cogsguard_train(monkeypatch: pytest.MonkeyPatch) -> None:
    original_cg_train = marlbro._cg_train
    captured_variants: list[str] | None = None

    def wrapped_cg_train(*args: object, **kwargs: object):
        nonlocal captured_variants
        variants = kwargs.get("variants")
        captured_variants = list(variants) if isinstance(variants, list) else None
        return original_cg_train(*args, **kwargs)

    monkeypatch.setattr(marlbro, "_cg_train", wrapped_cg_train)

    marlbro.build_two_policy_role_train_tool(variants=("milestones", "role_conditional"))

    assert captured_variants == ["milestones", "no_vibes"]


def test_marlbro_route_slot_ids_require_routed_adapter() -> None:
    with pytest.raises(ValueError, match="cortex_routed_adapter"):
        marlbro.build_two_policy_role_train_tool(slice_configs=_default_interleaved_routed_slice_configs())


def test_marlbro_supports_teacher_per_slice() -> None:
    tool = marlbro.build_two_policy_role_train_tool(
        slice_configs=(
            marlbro.MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=(0, 3, 6),
                policy_name="miner_policy",
                loss_suffix="miner",
                teacher=TeacherConfig(policy_uri="metta://policy/miner_teacher", mode="learned.kickstarter.mixed"),
            ),
            marlbro.MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=(1, 4, 7),
                policy_name="aligner_policy",
                loss_suffix="aligner",
                teacher=TeacherConfig(policy_uri="metta://policy/aligner_teacher", mode="learned.kickstarter.mixed"),
            ),
            marlbro.MarlbroSliceConfig(
                name="scrambler_slice",
                agent_indices=(2, 5),
                policy_name="scrambler_policy",
                loss_suffix="scrambler",
                teacher=TeacherConfig(
                    policy_uri="metta://policy/scrambler_teacher",
                    mode="learned.kickstarter.mixed",
                ),
            ),
        )
    )

    assert tool.scheduler is not None
    assert tool.trainer.losses.has_loss("miner_slice_kickstarter")
    assert tool.trainer.losses.has_loss("aligner_slice_kickstarter")
    assert tool.trainer.losses.has_loss("scrambler_slice_kickstarter")
    assert "miner_slice_teacher" in tool.policy_assets
    assert "aligner_slice_teacher" in tool.policy_assets
    assert "scrambler_slice_teacher" in tool.policy_assets

    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert "miner_slice_kickstarter" in slices["miner_slice"].losses
    assert "aligner_slice_kickstarter" in slices["aligner_slice"].losses
    assert "scrambler_slice_kickstarter" in slices["scrambler_slice"].losses
    assert "miner_slice_teacher" in slices["miner_slice"].policies
    assert "aligner_slice_teacher" in slices["aligner_slice"].policies
    assert "scrambler_slice_teacher" in slices["scrambler_slice"].policies


def test_marlbro_supports_top_level_scripted_teacher() -> None:
    tool = marlbro.train(
        teacher={
            "policy_uri": "metta://policy/nlanky",
            "mode": "scripted.supervisor.mixed",
        }
    )

    assert tool.training_env.supervisor_policy_uri == "metta://policy/nlanky"
    assert tool.scheduler is not None
    assert tool.trainer.losses.has_loss("miner_slice_supervisor")
    assert tool.trainer.losses.has_loss("aligner_slice_supervisor")
    assert tool.trainer.losses.has_loss("scrambler_slice_supervisor")
    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert "miner_slice_supervisor" in slices["miner_slice"].losses
    assert "aligner_slice_supervisor" in slices["aligner_slice"].losses
    assert "scrambler_slice_supervisor" in slices["scrambler_slice"].losses


def test_marlbro_routed_adapter_with_scripted_teacher_keeps_three_policies() -> None:
    tool = marlbro.train(
        routed_adapter={"enabled": True},
        teacher={
            "policy_uri": "metta://policy/nlanky",
            "mode": "scripted.supervisor.mixed",
        },
    )

    assert set(tool.policy_assets) == {"miner_policy", "aligner_policy", "scrambler_policy"}
    assert tool.training_env.supervisor_policy_uri == "metta://policy/nlanky"
    assert tool.scheduler is not None
    assert tool.trainer.losses.has_loss("miner_slice_supervisor")
    assert tool.trainer.losses.has_loss("aligner_slice_supervisor")
    assert tool.trainer.losses.has_loss("scrambler_slice_supervisor")
    slices = {slice_cfg.name: slice_cfg for slice_cfg in tool.trajectory_isolation.slices}
    assert slices["miner_slice"].policies == ["miner_policy"]
    assert slices["aligner_slice"].policies == ["aligner_policy"]
    assert slices["scrambler_slice"].policies == ["scrambler_policy"]
    assert "miner_slice_supervisor" in slices["miner_slice"].losses
    assert "aligner_slice_supervisor" in slices["aligner_slice"].losses
    assert "scrambler_slice_supervisor" in slices["scrambler_slice"].losses


def test_marlbro_rejects_combined_top_level_and_slice_teachers() -> None:
    with pytest.raises(ValueError, match="Cannot combine top-level teacher with slice-level teachers"):
        marlbro.build_two_policy_role_train_tool(
            teacher=TeacherConfig(policy_uri="metta://policy/nlanky", mode="scripted.supervisor.mixed"),
            slice_configs=(
                marlbro.MarlbroSliceConfig(
                    name="miner_slice",
                    agent_indices=(0, 3, 6),
                    policy_name="miner_policy",
                    loss_suffix="miner",
                    teacher=TeacherConfig(policy_uri="metta://policy/miner_teacher", mode="learned.kickstarter.mixed"),
                ),
                marlbro.MarlbroSliceConfig(
                    name="aligner_slice",
                    agent_indices=(1, 4, 7),
                    policy_name="aligner_policy",
                    loss_suffix="aligner",
                ),
                marlbro.MarlbroSliceConfig(
                    name="scrambler_slice",
                    agent_indices=(2, 5),
                    policy_name="scrambler_policy",
                    loss_suffix="scrambler",
                ),
            ),
        )


def test_marlbro_teacher_ppo_begin_step_gates_slice_critic_losses() -> None:
    ppo_begin_step = 123
    tool = marlbro.train(
        teacher={
            "policy_uri": "metta://policy/nlanky",
            "mode": "scripted.supervisor.mixed",
            "ppo_begin_step": ppo_begin_step,
        }
    )

    assert tool.scheduler is not None
    ppo_begin_train_gates = [
        gate for gate in tool.scheduler.run_gates if gate.phase == "train" and gate.begin_at_step == ppo_begin_step
    ]
    gate_loss_names = {gate.loss_instance_name for gate in ppo_begin_train_gates}
    assert {
        "ppo_actor_miner",
        "ppo_actor_aligner",
        "ppo_actor_scrambler",
        "ppo_critic_miner",
        "ppo_critic_aligner",
        "ppo_critic_scrambler",
    } <= gate_loss_names


def test_marlbro_rejects_top_level_sliced_teacher_mode() -> None:
    with pytest.raises(ValueError, match="unsupported for marlbro; use mixed mode"):
        marlbro.train(
            teacher={
                "policy_uri": "metta://policy/nlanky",
                "mode": "scripted.supervisor.sliced",
            }
        )

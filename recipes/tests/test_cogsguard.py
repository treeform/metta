"""Tests for the cogsguard recipe.

These tests verify that the cogsguard environment can be created and played.
"""

from __future__ import annotations

import random

import pytest

import metta.rl.curriculum as cc
from cogames.games.cogs_vs_clips.game.clips import ClipsConfig, ClipsVariant, clips_ship_map_names_in_map_config
from cogames.games.cogs_vs_clips.game.days import DayConfig, DaysVariant
from cogames.games.cogs_vs_clips.game.multi_team import GEAR
from cogames.play import ELEMENTS
from metta.agent.policies.puffer_default import PufferDefaultConfig
from metta.app_backend.tournament.referees.envs import get_game
from metta.rl.curriculum.task_generator import TaskGeneratorSet
from metta.rl.training.teacher import TeacherConfig
from metta.sweep.parameter_config import ParameterConfig
from mettagrid.config.obs_config import ObsConfig
from mettagrid.policy.policy_env_interface import PolicyEnvInterface

# Import after cogsguard to avoid circular import issues
from mettagrid.simulator import Simulation
from recipes.experiment import cogsguard
from recipes.prod import cogsguard_stable


def _getattr_path(target: object, dotted_path: str) -> object:
    current = target
    for part in dotted_path.split("."):
        current = getattr(current, part)
    return current


def _loss_surface_signature(
    *,
    losses,
    trajectory_isolation,
) -> tuple[tuple[str, ...], float, tuple[str, ...], object, tuple[tuple[str, tuple[str, ...]], ...]]:
    ppo_actor = losses["ppo_actor"]
    vibe_actor = losses.losses.get("ppo_vibe_actor")
    vibe_signature = None
    if vibe_actor is not None:
        vibe_signature = (
            vibe_actor.actor_name,
            vibe_actor.log_prob_key,
            vibe_actor.entropy_key,
            float(vibe_actor.loss_coef),
            tuple(vibe_actor.extra_action_keys),
        )
    return (
        tuple(losses.losses.keys()),
        float(ppo_actor.loss_coef),
        tuple(ppo_actor.extra_action_keys),
        vibe_signature,
        tuple((slice_cfg.name, tuple(slice_cfg.losses)) for slice_cfg in trajectory_isolation.slices),
    )


def _assert_role_tool_loss_surface_matches_env(tool) -> None:
    env = tool.evaluator.simulations[0].env
    assert env is not None
    before = _loss_surface_signature(losses=tool.trainer.losses, trajectory_isolation=tool.trajectory_isolation)
    losses = tool.trainer.losses.model_copy(deep=True)
    trajectory_isolation = tool.trajectory_isolation.model_copy(deep=True)
    losses.configure_for_policy_env(
        policy_env_info=PolicyEnvInterface.from_mg_cfg(env),
        trajectory_isolation=trajectory_isolation,
    )
    assert _loss_surface_signature(losses=losses, trajectory_isolation=trajectory_isolation) == before


class TestCogsguardEnvironment:
    """Test cogsguard environment creation and basic operation."""

    @pytest.mark.parametrize(
        ("layout", "expected_label"),
        [
            ("machina_1", "cogsguard_machina_1.basic"),
            ("arena", "cogsguard_arena.basic"),
        ],
    )
    def test_make_env_layout_switches_map(self, layout: str, expected_label: str) -> None:
        env_config = cogsguard.make_env(num_agents=4, max_steps=10, layout=layout)  # type: ignore[arg-type]
        assert env_config.label == expected_label

    def test_make_env_creates_valid_config(self) -> None:
        """Test that make_env creates a valid MettaGridConfig."""
        env_config = cogsguard.make_env(num_agents=4, max_steps=100)

        assert env_config is not None
        assert env_config.game.num_agents == 4
        assert env_config.game.max_steps == 100

        # Check resources are configured
        assert "energy" in env_config.game.resource_names
        assert "heart" in env_config.game.resource_names
        assert "hp" in env_config.game.resource_names

        # Check gear resources
        for gear_type in GEAR:
            assert gear_type in env_config.game.resource_names

        # Check element resources
        for element in ELEMENTS:
            assert element in env_config.game.resource_names

    def test_make_env_uses_cogsguard_obs_token_budget(self) -> None:
        env_config = cogsguard.make_env(num_agents=8, max_steps=100)

        assert env_config.game.obs.num_tokens == ObsConfig().num_tokens == 500

    def test_no_clips_make_env_matches_tournament_observation_space(self) -> None:
        env_config = cogsguard.make_env(num_agents=8, max_steps=100, variants="no_clips")
        season_env = get_game("cogsguard_machina_1_8agents").generate(seed=0)

        env_feature_names = [feature.name for feature in PolicyEnvInterface.from_mg_cfg(env_config).obs_features]
        season_feature_names = [feature.name for feature in PolicyEnvInterface.from_mg_cfg(season_env).obs_features]

        assert env_feature_names == season_feature_names

    def test_make_env_no_vibes_variant_disables_change_vibe(self) -> None:
        env_config = cogsguard.make_env(
            num_agents=8,
            max_steps=100,
            variants=("no_clips", "no_vibes"),
        )

        pei = PolicyEnvInterface.from_mg_cfg(env_config)

        assert env_config.game.actions.change_vibe.enabled is False
        assert pei.vibe_action_names == []

    def test_make_cogsguard_mission_can_configure_clips_before_make_env(self) -> None:
        mission = cogsguard._make_cogsguard_mission(
            num_agents=8,
            max_steps=300,
            variants=(
                ClipsVariant(
                    clips_config=ClipsConfig(
                        align_start=50,
                        align_interval=50,
                        scramble_start=25,
                        scramble_interval=50,
                    )
                ),
            ),
            layout="machina_1",
        )
        env_config = mission.make_env()

        assert env_config.game.events["neutral_to_clips"].timesteps[:5] == [50, 100, 150, 200, 250]
        assert env_config.game.events["cogs_to_neutral"].timesteps[:5] == [25, 75, 125, 175, 225]

    def test_make_cogsguard_mission_can_configure_days_before_make_env(self) -> None:
        mission = cogsguard._make_cogsguard_mission(
            num_agents=8,
            max_steps=300,
            variants=(DaysVariant(days_config=DayConfig(day_length=100)),),
            layout="machina_1",
        )
        env_config = mission.make_env()

        assert env_config.game.events["day"].timesteps[:4] == [0, 100, 200, 300]
        assert env_config.game.events["night"].timesteps[:3] == [50, 150, 250]

    def test_make_cogsguard_mission_can_disable_clips_before_make_env(self) -> None:
        mission = cogsguard._make_cogsguard_mission(
            num_agents=8,
            max_steps=300,
            variants=(ClipsVariant(num_ships=0, clips_config=ClipsConfig(disabled=True)),),
            layout="machina_1",
        )
        env_config = mission.make_env()

        assert not clips_ship_map_names_in_map_config(env_config.game.map_builder)
        assert all(
            not event_name.startswith(("neutral_to_clips", "cogs_to_neutral")) for event_name in env_config.game.events
        )

    def test_make_cogsguard_mission_copies_configured_variants(self) -> None:
        shared_variant = ClipsVariant(clips_config=ClipsConfig(align_start=50))
        mission = cogsguard._make_cogsguard_mission(
            num_agents=8,
            max_steps=300,
            variants=(shared_variant,),
            layout="machina_1",
        )

        mission.make_env()

        assert shared_variant.clips is None

    def test_environment_simulation_runs(self) -> None:
        """Test that the environment can be simulated for multiple steps."""
        env_config = cogsguard.make_env(num_agents=4, max_steps=100)
        sim = Simulation(env_config)

        # Verify simulation initialized correctly
        assert sim.num_agents == 4
        assert len(sim.action_names) > 0
        assert "noop" in sim.action_names

        # Run simulation for a few steps with random actions
        num_steps = 10
        for _step in range(num_steps):
            # Set random actions for each agent
            for agent_id in range(sim.num_agents):
                action = random.choice(sim.action_names)
                sim.agent(agent_id).set_action(action)

            sim.step()

            # Verify observations and rewards are valid
            obs = sim._c_sim.observations()
            rewards = sim._c_sim.rewards()
            terminals = sim._c_sim.terminals()

            assert obs.shape[0] == sim.num_agents
            assert rewards.shape[0] == sim.num_agents
            assert terminals.shape[0] == sim.num_agents

    def test_environment_with_noop_actions(self) -> None:
        """Test that the environment works with noop actions."""
        env_config = cogsguard.make_env(num_agents=2, max_steps=50)
        sim = Simulation(env_config)

        # Run with noop actions only
        for _ in range(5):
            for agent_id in range(sim.num_agents):
                sim.agent(agent_id).set_action("noop")
            sim.step()

        # Should complete without errors
        assert sim.current_step == 5

    def test_objects_configured_correctly(self) -> None:
        """Test that game objects are configured properly."""
        env_config = cogsguard.make_env(num_agents=4, max_steps=100)

        objects = env_config.game.objects
        assert len(objects) > 0

        # Check that key object types exist
        assert "wall" in objects
        # Station object names are team-prefixed (e.g. "c:hub").
        assert "c:hub" in objects
        assert "junction" in objects
        assert "c:miner" in objects
        assert "c:scout" in objects
        assert "c:aligner" in objects
        assert "c:scrambler" in objects

        # Check extractors for all elements
        for element in ELEMENTS:
            assert f"{element}_extractor" in objects


class TestCogsguardCurriculum:
    """Test cogsguard curriculum configuration."""

    def test_train_uses_cogsguard_obs_token_budget(self) -> None:
        tool = cogsguard.train()
        env_config = cc.Curriculum(tool.training_env.curriculum).get_task().config

        assert env_config.game.obs.num_tokens == ObsConfig().num_tokens == 500

    def test_make_curriculum_returns_valid_config(self) -> None:
        """Test that make_curriculum creates a valid curriculum config."""
        curriculum = cogsguard.make_curriculum()

        assert curriculum is not None
        # Check that the curriculum has tasks configured
        assert curriculum.task_generator is not None

    def test_make_curriculum_includes_fixed_maps(self) -> None:
        curriculum = cogsguard.make_curriculum(
            num_agents=4,
            include_fixed_maps=True,
            include_eval_missions=False,
        )
        task_generator = curriculum.task_generator
        assert task_generator is not None
        labels: list[str] = []
        cc.visit_task_generator_mg_configs(task_generator, lambda env: labels.append(env.label or ""))
        assert any("cogsguard_fixed_" in label for label in labels)

    def test_make_curriculum_buckets_map_builder_seed(self) -> None:
        curriculum = cogsguard.make_curriculum(
            num_agents=4,
            include_eval_missions=False,
            include_fixed_maps=False,
        )
        task_generator = curriculum.task_generator
        configs = (
            task_generator.task_generators if isinstance(task_generator, TaskGeneratorSet.Config) else [task_generator]
        )

        assert configs
        assert all("game.map_builder.seed" in config.buckets for config in configs)

    def test_make_curriculum_max_steps_buckets(self) -> None:
        buckets = [500, 1000, 2000]
        curriculum = cogsguard.make_curriculum(
            layout="arena",
            include_eval_missions=False,
            include_fixed_maps=False,
            max_steps=2000,
            max_steps_buckets=buckets,
        )
        task_generator = curriculum.task_generator
        assert isinstance(task_generator, TaskGeneratorSet.Config)
        steps: list[int] = []
        cc.visit_task_generator_mg_configs(task_generator, lambda env: steps.append(env.game.max_steps))
        assert sorted(set(steps)) == buckets

    def test_simulations_returns_valid_configs(self) -> None:
        """Test that simulations() returns valid simulation configs."""
        sims = cogsguard.simulations()

        assert len(sims) > 0
        for sim in sims:
            assert sim.suite == "cogsguard"
            assert sim.env is not None

    def test_simulations_honors_max_steps(self) -> None:
        sims = cogsguard.simulations(max_steps=321)
        assert sims[0].env.game.max_steps == 321

    def test_evaluate_honors_max_steps(self) -> None:
        tool = cogsguard.evaluate(policy_uris=[], max_steps=654)
        assert tool.simulations[0].env.game.max_steps == 654

    def test_play_honors_max_steps(self) -> None:
        tool = cogsguard.play(policy_uri="metta://policy/random", max_steps=987)
        assert tool.sim.env.game.max_steps == 987

    def test_train_honors_max_steps_for_evaluator(self) -> None:
        tool = cogsguard.train(max_steps=432)
        assert tool.evaluator.simulations[0].env.game.max_steps == 432

    def test_replay_honors_max_steps(self) -> None:
        tool = cogsguard.replay(policy_uri="metta://policy/random", max_steps=765)
        assert tool.sim.env.game.max_steps == 765


@pytest.mark.skip(reason="clips_wave_only variant not yet migrated to games.cogs_vs_clips")
def test_wave_only_variant_disables_followup_events() -> None:
    env_config = cogsguard.make_env(num_agents=4, max_steps=100, variants="clips_wave_only")
    events = env_config.game.events
    assert events["cogs_to_neutral"].timesteps == []
    assert events["neutral_to_clips"].timesteps == []


@pytest.mark.parametrize("num_agents", [2, 4, 8])
def test_environment_scales_with_agents(num_agents: int) -> None:
    """Test that the environment works with different agent counts."""
    env_config = cogsguard.make_env(num_agents=num_agents, max_steps=50)
    sim = Simulation(env_config)

    assert sim.num_agents == num_agents

    # Run a few steps
    for _ in range(3):
        for agent_id in range(sim.num_agents):
            sim.agent(agent_id).set_action("noop")
        sim.step()

    assert sim.current_step == 3


def test_train_with_smart_gear_teacher_policy_uri() -> None:
    teacher_uri = "metta://policy/role?gear=10"
    teacher = TeacherConfig(policy_uri=teacher_uri, mode="scripted.eer_cloner.sliced")

    tool = cogsguard.train(teacher=teacher)

    assert tool.training_env.supervisor_policy_uri == teacher_uri
    assert tool.trainer.losses.has_loss("teacher_led")
    assert tool.trainer.losses.has_loss("student_led")
    assert tool.scheduler is not None


def test_train_with_teacher_dict() -> None:
    tool = cogsguard.train(
        teacher={
            "policy_uri": "metta://policy/role?gear=10",
            "mode": "scripted.eer_cloner.sliced",
        }
    )
    assert tool.training_env.supervisor_policy_uri == "metta://policy/role?gear=10"
    assert tool.trainer.losses.has_loss("teacher_led")
    assert tool.trainer.losses.has_loss("student_led")
    assert tool.scheduler is not None


def test_train_does_not_enable_teacher_by_default() -> None:
    tool = cogsguard.train()

    assert tool.training_env.supervisor_policy_uri is None
    assert not tool.trainer.losses.has_loss("teacher_led")
    assert not tool.trainer.losses.has_loss("student_led")
    assert tool.scheduler is None
    assert tool.stats_reporter.progress_metric == "env_game/cogs/aligned.junction.held"
    assert "env_game/cogs/aligned.junction.held" in tool.stats_reporter.default_zero_metrics
    assert tool.training_env.step_info_keys == cogsguard.LIVE_CVC_STEP_INFO_KEYS
    assert "env_game/cogs/aligned.junction.held" in tool.training_env.step_info_keys
    assert "env_game/clips/aligned.junction.held" in tool.training_env.step_info_keys


def test_train_no_vibes_variant_disables_change_vibe_for_training_and_eval_envs() -> None:
    teacher_uri = "metta://policy/67e1606e-ded2-4273-9deb-ed6812d65fbb"
    tool = cogsguard.train(
        variants=("no_clips", "no_vibes"),
        teacher=TeacherConfig(policy_uri=teacher_uri, mode="scripted.eer_cloner.mixed"),
    )

    envs: list = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    assert all(env.game.actions.change_vibe.enabled is False for env in envs)
    assert tool.training_env.supervisor_policy_uri == teacher_uri
    assert tool.trainer.losses.has_loss("eer_cloner")
    assert not tool.trainer.losses.has_loss("ppo_vibe_actor")

    eval_env = tool.evaluator.simulations[0].env
    assert eval_env is not None
    assert eval_env.game.actions.change_vibe.enabled is False
    assert PolicyEnvInterface.from_mg_cfg(eval_env).vibe_action_names == []


@pytest.mark.parametrize("factory_name", ["miner", "aligner", "scout", "scrambler"])
def test_role_train_defaults_keep_vibe_actions_and_train_vibe_actor(factory_name: str) -> None:
    tool = getattr(cogsguard, factory_name)()

    envs: list = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    assert all(env.game.actions.change_vibe.enabled is True for env in envs)
    assert tool.trainer.losses.has_loss("ppo_vibe_actor")
    assert all(
        ("ppo_vibe_actor" in slice_cfg.losses) == ("ppo_actor" in slice_cfg.losses)
        for slice_cfg in tool.trajectory_isolation.slices
    )

    eval_env = tool.evaluator.simulations[0].env
    assert eval_env is not None
    assert eval_env.game.actions.change_vibe.enabled is True
    assert PolicyEnvInterface.from_mg_cfg(eval_env).vibe_action_names
    _assert_role_tool_loss_surface_matches_env(tool)


@pytest.mark.parametrize("factory_name", ["miner", "aligner", "scout", "scrambler"])
def test_role_train_no_vibes_variant_is_opt_in(factory_name: str) -> None:
    tool = getattr(cogsguard, factory_name)(
        variants=("no_objective", factory_name, "no_clips", "no_vibes"),
    )

    envs: list = []
    cc.visit_task_generator_mg_configs(tool.training_env.curriculum.task_generator, envs.append)

    assert envs
    assert all(env.game.actions.change_vibe.enabled is False for env in envs)
    assert not tool.trainer.losses.has_loss("ppo_vibe_actor")

    eval_env = tool.evaluator.simulations[0].env
    assert eval_env is not None
    assert eval_env.game.actions.change_vibe.enabled is False
    assert PolicyEnvInterface.from_mg_cfg(eval_env).vibe_action_names == []
    _assert_role_tool_loss_surface_matches_env(tool)


def test_role_train_teacher_slices_keep_vibe_actor_when_vibes_enabled() -> None:
    tool = cogsguard.miner(
        teacher=TeacherConfig(policy_uri="metta://policy/teacher", mode="scripted.eer_cloner.sliced"),
    )

    assert tool.scheduler is not None
    assert tool.trainer.losses.has_loss("ppo_vibe_actor")
    assert all(
        ("ppo_vibe_actor" in slice_cfg.losses) == ("ppo_actor" in slice_cfg.losses)
        for slice_cfg in tool.trajectory_isolation.slices
    )
    _assert_role_tool_loss_surface_matches_env(tool)


def test_train_uses_tuned_defaults_as_single_source_of_truth() -> None:
    tool = cogsguard.train()
    prefix_to_target = {
        "trainer": tool.trainer,
        "training_env": tool.training_env,
        "evaluator": tool.evaluator,
        "checkpointer": tool.checkpointer,
        "system": tool.system,
    }

    for key, expected in cogsguard._TUNED_PARAMS.items():
        prefix, dotted_path = key.split(".", 1)
        if prefix == "routed_adapter":
            continue

        actual = _getattr_path(prefix_to_target[prefix], dotted_path)
        if isinstance(expected, float):
            assert actual == pytest.approx(expected)
        else:
            assert actual == expected

    assert tool.checkpointer.epoch_interval == tool.evaluator.epoch_interval


def test_stable_teacher_baseline_matches_canonical_cogsguard_setup() -> None:
    tool = cogsguard_stable.train_teacher_baseline()
    env = tool.training_env.curriculum.task_generator.child_generator_config.mg_config

    assert tool.system.device == "cuda:0"
    assert tool.trainer.total_timesteps == 50_000_000_000
    assert tool.training_env.supervisor_policy_uri == TeacherConfig().policy_uri
    assert tool.trainer.losses.has_loss("supervisor")
    assert tool.scheduler is not None
    assert env.game.num_agents == 8
    assert env.label == "cogsguard_machina_1.basic.objective_mine"
    assert not clips_ship_map_names_in_map_config(env.game.map_builder)
    assert "cogs_to_neutral" not in env.game.events
    assert "neutral_to_clips" not in env.game.events


def test_stable_teacher_baseline_stable_check_caps_timesteps_to_1b() -> None:
    tool = cogsguard_stable.train_1b()

    assert tool.system.device == "cuda:0"
    assert tool.trainer.total_timesteps == 1_000_000_000
    assert tool.training_env.supervisor_policy_uri == TeacherConfig().policy_uri


def test_train_sweep_mode_uses_best_auc_routed_adapter_defaults() -> None:
    tool = cogsguard.train(sweep_mode=True)
    learner_arch = tool.policy_assets["learner0"].architecture
    assert learner_arch is not None
    assert learner_arch.cortex_routed_adapter is not None
    assert learner_arch.cortex_routed_adapter.rank == cogsguard._TUNED_PARAMS["routed_adapter.rank"]
    assert learner_arch.cortex_routed_adapter.trunk_lr_mult == pytest.approx(
        cogsguard._TUNED_PARAMS["routed_adapter.trunk_lr_mult"]
    )


def test_train_accepts_policy_architecture_spec_string() -> None:
    tool = cogsguard.train(
        policy_architecture="metta.agent.policies.puffer_default.PufferDefaultConfig(hidden_size=64)"
    )
    assert isinstance(tool.policy_assets["learner0"].architecture, PufferDefaultConfig)
    assert tool.policy_assets["learner0"].architecture.hidden_size == 64


def test_sweep_sweeps_hypers_and_fixes_variants_and_timesteps() -> None:
    tool = cogsguard.sweep("cogsguard.test")
    space = tool.search_space

    assert space["variants"] == ["milestones", "credit", "penalize_vibe_change"]
    assert space["trainer.total_timesteps"] == 3_000_000_000
    assert tool.protein_metric == "env_game/cogs/aligned.junction.held"

    # Ensure we sweep PPO/training hypers rather than the environment variants.
    assert isinstance(space["trainer.optimizer.learning_rate"], ParameterConfig)
    assert isinstance(space["trainer.losses.ppo_actor.clip_coef"], ParameterConfig)


def test_role_progress_metric_canonicalizes_objective_mine_factor() -> None:
    key, display = cogsguard._role_progress_metric(variants="objective_mine:10")

    assert key == "env_per_label_rewards/cogsguard_machina_1.basic.objective_mine"
    assert display == "objective_mine"

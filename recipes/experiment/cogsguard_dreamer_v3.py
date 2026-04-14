"""CogsGuard with a Dreamer V3-inspired latent world-model auxiliary loss."""

from __future__ import annotations

from typing import Literal, Optional, Sequence, cast

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import (
    EventProfile,
    resolve_event_profiles,
    split_variants,
)
from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum import CurriculumConfig
from metta.rl.loss.dreamer_v3 import DreamerV3AuxConfig
from metta.rl.training.scheduler import LossRunGate, SchedulerConfig
from metta.rl.training.teacher import TeacherConfig
from metta.sim.simulation_config import SimulationConfig
from mettagrid.config.handler_config import AllOf, Handler
from mettagrid.config.mettagrid_config import ResourceLimitsConfig
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_STEPS,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
    _make_cogsguard_mission,
)
from recipes.experiment.cogsguard import evaluate as _cg_evaluate
from recipes.experiment.cogsguard import play as _cg_play
from recipes.experiment.cogsguard import train as _cg_train

_DreamerV3Baseline = Literal["subho_v5", "plain"]
_GATE_100M_TIMESTEPS = 100_000_000
_DREAMER_WARMUP_STEPS = _GATE_100M_TIMESTEPS
_PARITY_BASELINE_TEACHER_POLICY_URI = "metta://policy/nlanky?miner=4&aligner=2&scrambler=2&disable_role_switching=1"
_PARITY_BASELINE_VARIANTS = ("no_clips", "objective_mine")
_SUBHO_V5_GEAR_RESOURCES = ["aligner", "scrambler", "miner", "scout"]


def _normalize_subho_v5_env(env, *, variants: str | Sequence[str] | None) -> None:
    variant_names = [variants] if isinstance(variants, str) else ([] if variants is None else list(variants))
    if "no_clips" in variant_names and ".no_clips" not in env.label:
        env.label = env.label.replace(".basic", ".basic.no_clips", 1)

    def _filter_on_tick(handler):
        """Rename hp_regen→regen, remove hp_death from on_tick handler tree."""
        if handler is None:
            return None
        if isinstance(handler, Handler):
            if handler.name == "hp_death":
                return None
            if handler.name == "hp_regen":
                handler.name = "regen"
            return handler
        if isinstance(handler, AllOf):
            kept = [h for h in (_filter_on_tick(h) for h in handler.handlers) if h is not None]
            return AllOf(handlers=kept) if len(kept) > 1 else (kept[0] if kept else None)
        return handler

    for agent in env.game.agents:
        agent.on_tick = _filter_on_tick(agent.on_tick)
        agent.inventory.limits["gear"] = ResourceLimitsConfig(
            base=0,
            max=1,
            resources=list(_SUBHO_V5_GEAR_RESOURCES),
            modifiers={"hp": 100},
        )
        agent.inventory.limits["heart"] = ResourceLimitsConfig(
            base=0,
            max=10,
            resources=["heart"],
            modifiers={"hp": 100},
        )


def _make_subho_v5_env(
    *,
    variants: str | Sequence[str] | None,
    num_agents: int,
    max_steps: int,
    event_profile: EventProfile,
    label_event_profile: bool,
    layout: _CogsGuardLayout,
):
    if layout != DEFAULT_LAYOUT:
        raise ValueError(f"subho_v5 baseline only supports layout={DEFAULT_LAYOUT!r}, got {layout!r}")
    mission_variants, reward_variants = split_variants(variants)
    mission_variants.extend(event_profile.variants)
    mission = _make_cogsguard_mission(
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        variants=mission_variants,
    )
    env = mission.make_env()
    apply_reward_variants(env, variants=reward_variants)
    _normalize_subho_v5_env(env, variants=variants)
    if label_event_profile:
        env.label = f"{env.label}.{event_profile.name}"
    return env


def _make_subho_v5_curriculum(
    *,
    variants: str | Sequence[str] | None,
    num_agents: int,
    max_steps: int,
    max_steps_buckets: Sequence[int] | None,
    seed_span: cc.Span | None,
    event_profiles: Sequence[EventProfile] | None,
    layout: _CogsGuardLayout,
) -> CurriculumConfig:
    resolved_seed_span = cc.Span(0, 1_000_000) if seed_span is None else seed_span
    resolved_event_profiles = resolve_event_profiles(cast(Sequence[EventProfile] | None, event_profiles))
    label_event_profiles = event_profiles is not None
    resolved_max_steps = [max_steps] if max_steps_buckets is None else list(max_steps_buckets)
    task_generators = []
    for bucket_steps in resolved_max_steps:
        for event_profile in resolved_event_profiles:
            env = _make_subho_v5_env(
                variants=variants,
                num_agents=num_agents,
                max_steps=bucket_steps,
                event_profile=event_profile,
                label_event_profile=label_event_profiles,
                layout=layout,
            )
            task_gen = cc.BucketedTaskGenerator.Config(child_generator_config=cc.single_task(env))
            task_gen.add_bucket("game.map_builder.seed", [resolved_seed_span])
            task_generators.append(task_gen)
    tasks = (
        task_generators[0] if len(task_generators) == 1 else cc.TaskGeneratorSet.Config(task_generators=task_generators)
    )
    return tasks.to_curriculum()


def train(
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: PolicyArchitecture | str | None = None,
    teacher: Optional[TeacherConfig] = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    baseline: _DreamerV3Baseline = "subho_v5",
    gate_100m: bool = False,
    dreamer_warmup_steps: int = _DREAMER_WARMUP_STEPS,
) -> tools.TrainTool:
    resolved_teacher = teacher
    resolved_variants = variants
    resolved_event_profiles = event_profiles
    resolved_curriculum = curriculum
    resolved_cg_variants = variants
    baseline_eval_env = None
    if baseline == "subho_v5":
        if resolved_teacher is None:
            resolved_teacher = TeacherConfig(
                policy_uri=_PARITY_BASELINE_TEACHER_POLICY_URI,
                steps=10_000_000_000,
                anneal_start_step=2_500_000_000,
            )
        if resolved_variants is None:
            resolved_variants = _PARITY_BASELINE_VARIANTS
        resolved_cg_variants = resolved_variants
        if resolved_curriculum is None:
            resolved_curriculum = _make_subho_v5_curriculum(
                variants=resolved_variants,
                num_agents=num_agents,
                max_steps=max_steps,
                max_steps_buckets=max_steps_buckets,
                seed_span=seed_span,
                event_profiles=resolved_event_profiles,
                layout=layout,
            )
        if layout == DEFAULT_LAYOUT:
            baseline_event_profiles = resolve_event_profiles(
                cast(Sequence[EventProfile] | None, resolved_event_profiles)
            )
            baseline_eval_env = _make_subho_v5_env(
                variants=resolved_variants,
                num_agents=num_agents,
                max_steps=max_steps,
                event_profile=baseline_event_profiles[0],
                label_event_profile=resolved_event_profiles is not None,
                layout=layout,
            )

    tt = _cg_train(
        curriculum=resolved_curriculum,
        policy_architecture=policy_architecture,
        teacher=resolved_teacher,
        variants=resolved_cg_variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=resolved_event_profiles,
    )
    if baseline_eval_env is not None:
        baseline_sim = SimulationConfig(suite="cogsguard", name=f"basic_{layout}", env=baseline_eval_env)
        if tt.evaluator.simulations:
            tt.evaluator.simulations = [baseline_sim, *tt.evaluator.simulations[1:]]
        else:
            tt.evaluator.simulations = [baseline_sim]
    if baseline == "subho_v5":
        tt.trainer.optimizer.momentum = 0.9
        tt.trainer.optimizer.weight_decay = 0.01
        tt.trainer.optimizer.eps = 5.0833278919526e-07
        tt.trainer.optimizer.warmup_steps = 1000
        tt.trainer.advantage.gamma = 1.0
        tt.trainer.advantage.gae_lambda = 0.95
        for slice_cfg in tt.trajectory_isolation.slices:
            slice_cfg.advantage = tt.trainer.advantage
        tt.checkpointer.epoch_interval = 100
        tt.evaluator.epoch_interval = 100
        tt.evaluator.evaluate_local = False
    if gate_100m:
        tt.trainer.total_timesteps = _GATE_100M_TIMESTEPS
        tt.evaluator.epoch_interval = 0
        tt.wandb_aborter.epoch_interval = 1
        tt.stats_reporter.progress_metric = "experience/rewards"
    tt.trainer.losses.add_loss(
        "dreamer_v3_aux",
        DreamerV3AuxConfig(
            rollout_horizon=2,
            hidden_dims=[128, 128],
            learning_rate=3e-4,
            consistency_coef=0.25,
            reward_coef=0.1,
            value_coef=0.1,
            continue_coef=0.05,
            representation_coef=0.02,
        ),
    )
    matching_slices = [
        slice_cfg
        for slice_cfg in tt.trajectory_isolation.slices
        if isinstance(getattr(slice_cfg, "losses", None), list) and "ppo_actor" in slice_cfg.losses
    ]
    if not matching_slices:
        available_slices = [getattr(slice_cfg, "name", "<unnamed>") for slice_cfg in tt.trajectory_isolation.slices]
        raise ValueError(
            f"Cannot attach dreamer_v3_aux to a slice without ppo_actor. Available slices: {available_slices}"
        )
    for slice_cfg in matching_slices:
        if "dreamer_v3_aux" in slice_cfg.losses:
            continue
        insert_after = "ppo_vibe_actor" if "ppo_vibe_actor" in slice_cfg.losses else "ppo_actor"
        slice_cfg.losses.insert(slice_cfg.losses.index(insert_after) + 1, "dreamer_v3_aux")
    if tt.scheduler is None:
        tt.scheduler = SchedulerConfig()
    tt.scheduler.run_gates.extend(
        (
            LossRunGate(
                loss_instance_name="dreamer_v3_aux",
                phase="rollout",
                begin_at_step=dreamer_warmup_steps,
            ),
            LossRunGate(
                loss_instance_name="dreamer_v3_aux",
                phase="train",
                begin_at_step=dreamer_warmup_steps,
            ),
        )
    )
    return tt


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    max_steps: int = DEFAULT_MAX_STEPS,
) -> tools.EvaluateTool:
    return _cg_evaluate(policy_uris=policy_uris, variants=variants, layout=layout, max_steps=max_steps)


def play(
    policy_uri: Optional[str] = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    seed: int = 42,
) -> tools.PlayTool:
    return _cg_play(
        policy_uri=policy_uri,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        seed=seed,
    )

"""CogsGuard with interleaved role-specialist trajectory isolation.

This recipe defaults to global-id modulo interleaving, equivalent to:
- ``agent_id % 3 == 0`` -> miner policy slice
- ``agent_id % 3 == 1`` -> aligner policy slice
- ``agent_id % 3 == 2`` -> scrambler policy slice

When callers override ``slice_configs``, those resolved ``agent_indices`` and
the per-slice role encoded by ``loss_suffix`` define trajectory isolation,
agent-id role assignment, and reward shaping.
"""

from __future__ import annotations

from typing import Optional, Sequence

from cortex.config import RoutedAdapterConfig
from pydantic import Field, model_validator

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.game.days import DayConfig, DaysVariant
from cogames.games.cogs_vs_clips.game.heart import HeartVariant
from cogames.games.cogs_vs_clips.game.teams.hub import TeamHubVariant
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile
from metta.agent.policies.cnn_shared_critic import CnnSharedCriticConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum.curriculum import CurriculumConfig
from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.training.scheduler import LossRunGate, SchedulerConfig, ScheduleRule
from metta.rl.training.teacher import TeacherConfig, apply_teacher_phase
from metta.rl.training.trajectory_isolation import (
    AdvantageConfig,
    TrajectoryIsolationConfig,
    TrajectoryIsolationSliceConfig,
)
from metta.tools.utils.auto_config import auto_run_name
from mettagrid.base_config import Config
from recipes.experiment import cogsguard_four_score as four_score
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_MAX_STEPS,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
)
from recipes.experiment.cogsguard import (
    evaluate as _cg_evaluate,
)
from recipes.experiment.cogsguard import (
    play as _cg_play,
)
from recipes.experiment.cogsguard import (
    train as _cg_train,
)
from recipes.experiment.cogsguard_roles import (
    ROLE_CONDITIONAL_ROLE_NAMES,
    apply_role_surface,
    apply_role_surface_to_curriculum,
    normalize_role_surface_variants,
    role_assignments_from_slices,
)


class MarlbroSliceConfig(Config):
    name: str = Field(min_length=1)
    agent_indices: tuple[int, ...]
    policy_name: str = Field(min_length=1)
    loss_suffix: str = Field(min_length=1)
    route_slot_ids: tuple[int, ...] | None = None
    advantage: AdvantageConfig = Field(default_factory=AdvantageConfig)
    actor_loss: PPOActorConfig = Field(default_factory=PPOActorConfig)
    critic_loss: PPOCriticConfig = Field(default_factory=PPOCriticConfig)
    teacher: TeacherConfig | None = None

    @model_validator(mode="after")
    def _validate_fields(self) -> "MarlbroSliceConfig":
        TrajectoryIsolationSliceConfig(
            name=self.name,
            env_ratio=1.0,
            agent_indices=self.agent_indices,
            policies=[self.policy_name],
            losses=[self.loss_suffix],
            route_slot_ids=self.route_slot_ids,
            advantage=self.advantage,
        )
        return self


def _modulo_agent_indices(*, num_agents: int, role_count: int, role_index: int) -> tuple[int, ...]:
    return tuple(range(role_index, num_agents, role_count))


def _default_marlbro_slice_configs(*, num_agents: int = DEFAULT_NUM_AGENTS) -> tuple[MarlbroSliceConfig, ...]:
    return (
        MarlbroSliceConfig(
            name="miner_slice",
            agent_indices=_modulo_agent_indices(num_agents=num_agents, role_count=3, role_index=0),
            policy_name="miner_policy",
            loss_suffix="miner",
        ),
        MarlbroSliceConfig(
            name="aligner_slice",
            agent_indices=_modulo_agent_indices(num_agents=num_agents, role_count=3, role_index=1),
            policy_name="aligner_policy",
            loss_suffix="aligner",
        ),
        MarlbroSliceConfig(
            name="scrambler_slice",
            agent_indices=_modulo_agent_indices(num_agents=num_agents, role_count=3, role_index=2),
            policy_name="scrambler_policy",
            loss_suffix="scrambler",
        ),
    )


def resolve_marlbro_slice_configs(
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] | None,
    *,
    num_agents: int,
) -> tuple[MarlbroSliceConfig, ...]:
    return tuple(
        (slice_cfg if isinstance(slice_cfg, MarlbroSliceConfig) else MarlbroSliceConfig.model_validate(slice_cfg))
        for slice_cfg in (
            _default_marlbro_slice_configs(num_agents=num_agents) if slice_configs is None else slice_configs
        )
    )


def build_two_policy_role_train_tool(
    *,
    run: str | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
    variants: str | Sequence[str] | None = ("milestones",),
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    routed_adapter: RoutedAdapterConfig | dict[str, object] | None = None,
    run_name_prefix: str = "marlbro_interleaved_roles",
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] | None = None,
) -> tools.TrainTool:
    """Build an interleaved role-specialist training tool.

    By default, ``slice_configs`` implement the modulo-style interleaving above.
    If callers override them, the resolved ``agent_indices`` and per-slice role
    encoded by ``loss_suffix`` become the single source of truth for slice
    membership and role-conditional reward routing.
    """
    if isinstance(teacher, dict):
        teacher = TeacherConfig.model_validate(teacher)

    if isinstance(routed_adapter, dict):
        routed_adapter_overrides = dict(routed_adapter)
        routed_adapter_overrides.setdefault("num_slots", num_agents)
        routed_adapter = RoutedAdapterConfig.model_validate(routed_adapter_overrides)
    resolved_routed_adapter = None if routed_adapter is not None and not routed_adapter.enabled else routed_adapter
    using_default_slice_configs = slice_configs is None
    resolved_slice_configs = resolve_marlbro_slice_configs(slice_configs, num_agents=num_agents)
    if (
        resolved_routed_adapter is not None
        and using_default_slice_configs
        and len({len(slice_cfg.agent_indices) for slice_cfg in resolved_slice_configs}) == 1
    ):
        shared_policy_name = "shared_policy"
        resolved_slice_configs = tuple(
            cfg.model_copy(
                update={
                    "policy_name": shared_policy_name,
                    "route_slot_ids": cfg.agent_indices,
                }
            )
            for cfg in resolved_slice_configs
        )
    resolved_policy_architecture = policy_architecture or CnnSharedCriticConfig()
    if resolved_routed_adapter is not None:
        if not hasattr(resolved_policy_architecture, "cortex_routed_adapter"):
            raise ValueError(
                "routed_adapter requires policy_architecture to expose cortex_routed_adapter. "
                "Pass an architecture that supports routed adapters."
            )
        if getattr(resolved_policy_architecture, "cortex_routed_adapter", None) is not None:
            raise ValueError(
                "routed_adapter was provided, but policy_architecture already sets cortex_routed_adapter. "
                "Remove one of them."
            )
        resolved_policy_architecture = resolved_policy_architecture.model_copy(
            update={"cortex_routed_adapter": resolved_routed_adapter}
        )

    slice_names = [cfg.name for cfg in resolved_slice_configs]
    if len(set(slice_names)) != len(slice_names):
        raise ValueError(f"Slice names must be unique, got {slice_names}")
    loss_suffixes = [cfg.loss_suffix for cfg in resolved_slice_configs]
    if len(set(loss_suffixes)) != len(loss_suffixes):
        raise ValueError(f"Slice loss_suffix values must be unique, got {loss_suffixes}")
    unsupported_role_names = sorted(set(loss_suffixes) - ROLE_CONDITIONAL_ROLE_NAMES)
    if unsupported_role_names:
        supported_role_names = ", ".join(sorted(ROLE_CONDITIONAL_ROLE_NAMES))
        raise ValueError(
            f"Marlbro slice loss_suffix values must be supported role names, got {unsupported_role_names}. "
            f"Supported role names: {supported_role_names}"
        )
    for cfg in resolved_slice_configs:
        teacher_cfg = cfg.teacher
        if teacher_cfg is None or not teacher_cfg.enabled:
            continue
        if teacher_cfg.mode.endswith(".sliced"):
            raise ValueError(f"Slice '{cfg.name}' teacher mode '{teacher_cfg.mode}' is unsupported; use mixed mode")
        if teacher_cfg.mode.startswith("scripted."):
            raise ValueError(
                f"Slice '{cfg.name}' teacher mode '{teacher_cfg.mode}' is unsupported for per-slice teachers; "
                "use learned kickstarter modes"
            )
    if (
        teacher is not None
        and teacher.enabled
        and any(cfg.teacher is not None and cfg.teacher.enabled for cfg in resolved_slice_configs)
    ):
        raise ValueError("Cannot combine top-level teacher with slice-level teachers")
    if teacher is not None and teacher.enabled and teacher.mode.endswith(".sliced"):
        raise ValueError(f"Top-level teacher mode '{teacher.mode}' is unsupported for marlbro; use mixed mode")

    role_names_by_agent = role_assignments_from_slices(
        num_agents=num_agents,
        slice_roles=((cfg.agent_indices, cfg.loss_suffix) for cfg in resolved_slice_configs),
    )
    resolved_variants = normalize_role_surface_variants(variants)

    tt = _cg_train(
        curriculum=curriculum,
        policy_architecture=resolved_policy_architecture,
        teacher=None,
        variants=resolved_variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
    )

    policy_run_namespace = run or auto_run_name(prefix=run_name_prefix)
    tt.run = policy_run_namespace

    policy_slice_agents: dict[str, int] = {}
    for cfg in resolved_slice_configs:
        slice_agent_count = len(cfg.agent_indices)
        if cfg.policy_name in policy_slice_agents and policy_slice_agents[cfg.policy_name] != slice_agent_count:
            raise ValueError(
                f"Policy '{cfg.policy_name}' is used by slices with inconsistent widths "
                f"({policy_slice_agents[cfg.policy_name]} vs {slice_agent_count})"
            )
        policy_slice_agents[cfg.policy_name] = slice_agent_count

    base_architecture = resolved_policy_architecture
    tt.policy_assets = {
        policy_name: PolicyAssetConfig(
            run=f"{policy_run_namespace}.{policy_name}",
            architecture=(
                base_architecture.model_copy(update={"agents_per_env_slice": slice_agent_count})
                if hasattr(base_architecture, "agents_per_env_slice")
                else base_architecture.model_copy(deep=True)
            ),
        )
        for policy_name, slice_agent_count in policy_slice_agents.items()
    }
    for cfg in resolved_slice_configs:
        if cfg.route_slot_ids is None:
            continue
        arch = tt.policy_assets[cfg.policy_name].architecture
        if arch is None:
            raise ValueError(f"Slice '{cfg.name}' route_slot_ids requires a policy architecture")
        routed_adapter = getattr(arch, "cortex_routed_adapter", None)
        num_slots = None if routed_adapter is None or not routed_adapter.enabled else int(routed_adapter.num_slots)
        if num_slots is None:
            raise ValueError(
                f"Slice '{cfg.name}' route_slot_ids requires policy '{cfg.policy_name}' to enable cortex_routed_adapter"
            )
        invalid_slots = [slot_id for slot_id in cfg.route_slot_ids if int(slot_id) >= num_slots]
        if invalid_slots:
            raise ValueError(
                f"Slice '{cfg.name}' route_slot_ids {invalid_slots} are out of range for num_slots={num_slots}"
            )

    apply_role_surface_to_curriculum(tt.training_env.curriculum, role_names_by_agent)
    for simulation in tt.evaluator.simulations:
        apply_role_surface(simulation.env, role_names_by_agent)
    tt.trainer.losses.losses.pop("ppo_vibe_actor", None)

    tt.trainer.losses.losses.pop("ppo_actor", None)
    tt.trainer.losses.losses.pop("ppo_critic", None)
    for cfg in resolved_slice_configs:
        loss_suffix = cfg.loss_suffix
        tt.trainer.losses.add_loss(f"ppo_actor_{loss_suffix}", cfg.actor_loss)
        tt.trainer.losses.add_loss(f"ppo_critic_{loss_suffix}", cfg.critic_loss)

    tt.trajectory_isolation = TrajectoryIsolationConfig(
        num_agents_per_env=num_agents,
        slices=[
            TrajectoryIsolationSliceConfig(
                name=cfg.name,
                agent_indices=cfg.agent_indices,
                env_ratio=1.0,
                policies=[cfg.policy_name],
                losses=[
                    f"ppo_critic_{cfg.loss_suffix}",
                    f"ppo_actor_{cfg.loss_suffix}",
                ],
                route_slot_ids=cfg.route_slot_ids,
                advantage=cfg.advantage,
            )
            for cfg in resolved_slice_configs
        ],
    )

    scheduler_run_gates: list[LossRunGate] = []
    scheduler_rules: list[ScheduleRule] = []
    for cfg in resolved_slice_configs:
        teacher_cfg = cfg.teacher
        if teacher_cfg is None or not teacher_cfg.enabled:
            continue
        apply_teacher_phase(
            trainer_cfg=tt.trainer,
            losses=tt.trainer.losses,
            policy_assets=tt.policy_assets,
            training_env_cfg=tt.training_env,
            scheduler_rules=scheduler_rules,
            scheduler_run_gates=scheduler_run_gates,
            teacher_cfg=teacher_cfg,
            trajectory_isolation=tt.trajectory_isolation,
            name_prefix=f"{cfg.name}_",
            target_slice_name=cfg.name,
        )
    if teacher is not None and teacher.enabled:
        if teacher.mode.endswith(".mixed"):
            for cfg in resolved_slice_configs:
                apply_teacher_phase(
                    trainer_cfg=tt.trainer,
                    losses=tt.trainer.losses,
                    policy_assets=tt.policy_assets,
                    training_env_cfg=tt.training_env,
                    scheduler_rules=scheduler_rules,
                    scheduler_run_gates=scheduler_run_gates,
                    teacher_cfg=teacher,
                    trajectory_isolation=tt.trajectory_isolation,
                    name_prefix=f"{cfg.name}_",
                    target_slice_name=cfg.name,
                )
        else:
            apply_teacher_phase(
                trainer_cfg=tt.trainer,
                losses=tt.trainer.losses,
                policy_assets=tt.policy_assets,
                training_env_cfg=tt.training_env,
                scheduler_rules=scheduler_rules,
                scheduler_run_gates=scheduler_run_gates,
                teacher_cfg=teacher,
                trajectory_isolation=tt.trajectory_isolation,
            )
    if scheduler_run_gates or scheduler_rules:
        tt.scheduler = SchedulerConfig(run_gates=scheduler_run_gates, rules=scheduler_rules)
    return tt


def train(
    run: str | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    teacher: Optional[TeacherConfig] = None,
    routed_adapter: RoutedAdapterConfig | dict[str, object] | None = None,
    supervisor_policy_uri: str = "metta://policy/nlanky",
    teacher_led_proportion: float = 0.0,
    variants: str | Sequence[str] | None = ("milestones",),
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = DEFAULT_MAX_STEPS,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    miner_slice: MarlbroSliceConfig | dict[str, object] | None = None,
    aligner_slice: MarlbroSliceConfig | dict[str, object] | None = None,
    scrambler_slice: MarlbroSliceConfig | dict[str, object] | None = None,
) -> tools.TrainTool:
    """CogsGuard with interleaved miner/aligner/scrambler slices."""

    _ = supervisor_policy_uri, teacher_led_proportion
    if miner_slice is None and aligner_slice is None and scrambler_slice is None:
        slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] | None = None
    else:
        base_slice_configs = _default_marlbro_slice_configs(num_agents=num_agents)
        slice_overrides = (miner_slice, aligner_slice, scrambler_slice)
        slice_configs = tuple(
            default_cfg
            if override is None
            else (
                override
                if isinstance(override, MarlbroSliceConfig)
                else MarlbroSliceConfig.model_validate({**default_cfg.model_dump(), **override})
            )
            for default_cfg, override in zip(base_slice_configs, slice_overrides, strict=True)
        )
    return build_two_policy_role_train_tool(
        run=run,
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=teacher,
        routed_adapter=routed_adapter,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
        run_name_prefix="marlbro_interleaved_roles",
        slice_configs=slice_configs,
    )


def legacy_benchmark_train(
    run: str | None = None,
    total_timesteps: int = 50_000_000_000,
    forward_pass_minibatch_target_size: int = 8192,
    num_workers: int = 16,
    checkpoint_epoch_interval: int = 10,
) -> tools.TrainTool:
    tt = build_two_policy_role_train_tool(
        run=run,
        variants=(
            "milestones",
            "no_clips",
            HeartVariant(limit=3),
            TeamHubVariant(initial_hearts={"cogs": 120}),
        ),
        event_profiles=(
            EventProfile(
                name="no_weather",
                variants=(DaysVariant(days_config=DayConfig(day_solar=0, night_solar=0)),),
            ),
        ),
        slice_configs=(
            MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=(0, 1, 2, 3),
                policy_name="miner_policy",
                loss_suffix="miner",
            ),
            MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=(4, 5, 6, 7),
                policy_name="aligner_policy",
                loss_suffix="aligner",
            ),
        ),
    )
    tt.training_env.forward_pass_minibatch_target_size = forward_pass_minibatch_target_size
    tt.training_env.num_workers = num_workers
    tt.training_env.auto_workers = False
    tt.trainer.total_timesteps = total_timesteps
    tt.evaluator.epoch_interval = 0
    tt.evaluator.evaluate_local = False
    tt.evaluator.skip_git_check = True
    tt.checkpointer.epoch_interval = checkpoint_epoch_interval
    return tt


def four_score_train(
    run: str | None = "relh.h200.fourscore.marlbro.4miner4aligner.50b.20260408a",
    total_timesteps: int = 50_000_000_000,
    checkpoint_epoch_interval: int = 10,
    cogs_per_team: int = four_score.DEFAULT_COGS_PER_TEAM,
    num_teams: int = four_score.DEFAULT_NUM_TEAMS,
    max_steps: int = four_score.DEFAULT_MAX_STEPS,
    obs_num_tokens: int = four_score.DEFAULT_OBS_NUM_TOKENS,
    forward_pass_minibatch_target_size: int = four_score.DEFAULT_FORWARD_PASS_MINIBATCH_TARGET_SIZE,
    minibatch_size: int = four_score.DEFAULT_MINIBATCH_SIZE,
    num_workers: int = 16,
) -> tools.TrainTool:
    env = four_score.make_env(
        cogs_per_team=cogs_per_team,
        num_teams=num_teams,
        max_steps=max_steps,
        obs_num_tokens=obs_num_tokens,
    )
    total_agents = cogs_per_team * num_teams
    tt = build_two_policy_role_train_tool(
        run=run,
        curriculum=four_score.make_curriculum(env=env),
        num_agents=total_agents,
        max_steps=max_steps,
        include_eval_missions=False,
        include_fixed_maps=False,
        slice_configs=(
            MarlbroSliceConfig(
                name="miner_slice",
                agent_indices=tuple(range(0, total_agents, 2)),
                policy_name="miner_policy",
                loss_suffix="miner",
            ),
            MarlbroSliceConfig(
                name="aligner_slice",
                agent_indices=tuple(range(1, total_agents, 2)),
                policy_name="aligner_policy",
                loss_suffix="aligner",
            ),
        ),
    )
    tt.training_env.forward_pass_minibatch_target_size = int(forward_pass_minibatch_target_size)
    tt.training_env.num_workers = num_workers
    tt.training_env.auto_workers = False
    tt.trainer.minibatch_size = int(minibatch_size)
    tt.trainer.total_timesteps = total_timesteps
    tt.evaluator.epoch_interval = 0
    tt.evaluator.evaluate_local = False
    tt.evaluator.skip_git_check = True
    tt.checkpointer.epoch_interval = checkpoint_epoch_interval
    tt.evaluator.simulations = four_score.simulations(
        env=env,
        cogs_per_team=cogs_per_team,
        num_teams=num_teams,
        max_steps=max_steps,
        obs_num_tokens=obs_num_tokens,
    )
    tt.training_env.step_info_keys = tuple(
        sorted(set(tt.training_env.step_info_keys + (four_score.FOUR_SCORE_HELD_AVG_METRIC,)))
    )
    tt.stats_reporter.default_zero_metrics = tt.stats_reporter.default_zero_metrics + (
        four_score.FOUR_SCORE_HELD_AVG_METRIC,
    )
    tt.stats_reporter.progress_metric = four_score.FOUR_SCORE_HELD_AVG_METRIC
    tt.stats_reporter.progress_metric_label = "held_avg"
    return tt


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] | None = None,
) -> tools.EvaluateTool:
    resolved_slice_configs = resolve_marlbro_slice_configs(slice_configs, num_agents=num_agents)
    role_names_by_agent = role_assignments_from_slices(
        num_agents=num_agents,
        slice_roles=((cfg.agent_indices, cfg.loss_suffix) for cfg in resolved_slice_configs),
    )
    tool = _cg_evaluate(
        policy_uris=policy_uris,
        variants=normalize_role_surface_variants(variants),
        layout=layout,
        num_agents=num_agents,
    )
    for simulation in tool.simulations:
        apply_role_surface(simulation.env, role_names_by_agent)
    return tool


def play(
    policy_uri: Optional[str] = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] | None = None,
) -> tools.PlayTool:
    resolved_slice_configs = resolve_marlbro_slice_configs(slice_configs, num_agents=num_agents)
    role_names_by_agent = role_assignments_from_slices(
        num_agents=num_agents,
        slice_roles=((cfg.agent_indices, cfg.loss_suffix) for cfg in resolved_slice_configs),
    )
    tool = _cg_play(
        policy_uri=policy_uri,
        variants=normalize_role_surface_variants(variants),
        layout=layout,
        num_agents=num_agents,
    )
    apply_role_surface(tool.sim.env, role_names_by_agent)
    return tool

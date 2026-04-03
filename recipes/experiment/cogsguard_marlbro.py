"""CogsGuard with interleaved role-specialist trajectory isolation.

This recipe defaults to the standard 8-cog Machina interleaving, equivalent to:
- ``agent_id % 3 == 0`` -> miner policy slice
- ``agent_id % 3 == 1`` -> aligner policy slice
- ``agent_id % 3 == 2`` -> scrambler policy slice

When callers override ``slice_configs``, those resolved ``agent_indices`` and
the per-slice role encoded by ``loss_suffix`` define trajectory isolation,
fixed role assignment, and reward shaping.
"""

from __future__ import annotations

from typing import Optional, Sequence

from cortex.config import RoutedAdapterConfig
from pydantic import Field, model_validator

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import EventProfile, split_variants
from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants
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
    apply_fixed_role_vibes,
    apply_fixed_role_vibes_to_curriculum,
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


DEFAULT_MARLBRO_SLICE_CONFIGS: tuple[MarlbroSliceConfig, ...] = (
    MarlbroSliceConfig(
        name="miner_slice",
        agent_indices=(0, 3, 6),
        policy_name="miner_policy",
        loss_suffix="miner",
    ),
    MarlbroSliceConfig(
        name="aligner_slice",
        agent_indices=(1, 4, 7),
        policy_name="aligner_policy",
        loss_suffix="aligner",
    ),
    MarlbroSliceConfig(
        name="scrambler_slice",
        agent_indices=(2, 5),
        policy_name="scrambler_policy",
        loss_suffix="scrambler",
    ),
)


def _shared_policy_default_slice_configs() -> tuple[MarlbroSliceConfig, ...]:
    shared_policy_name = "shared_policy"
    return tuple(
        cfg.model_copy(
            update={
                "policy_name": shared_policy_name,
                "route_slot_ids": cfg.agent_indices,
            }
        )
        for cfg in DEFAULT_MARLBRO_SLICE_CONFIGS
    )


def _merge_default_slice_config(
    default_cfg: MarlbroSliceConfig,
    override: MarlbroSliceConfig | dict[str, object] | None,
) -> MarlbroSliceConfig:
    if override is None:
        return default_cfg
    if isinstance(override, MarlbroSliceConfig):
        return override
    return MarlbroSliceConfig.model_validate({**default_cfg.model_dump(), **override})


def _resolve_named_train_slice_configs(
    *,
    miner_slice: MarlbroSliceConfig | dict[str, object] | None,
    aligner_slice: MarlbroSliceConfig | dict[str, object] | None,
    scrambler_slice: MarlbroSliceConfig | dict[str, object] | None,
) -> tuple[MarlbroSliceConfig, ...]:
    return (
        _merge_default_slice_config(DEFAULT_MARLBRO_SLICE_CONFIGS[0], miner_slice),
        _merge_default_slice_config(DEFAULT_MARLBRO_SLICE_CONFIGS[1], aligner_slice),
        _merge_default_slice_config(DEFAULT_MARLBRO_SLICE_CONFIGS[2], scrambler_slice),
    )


def resolve_marlbro_slice_configs(
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]],
) -> tuple[MarlbroSliceConfig, ...]:
    return tuple(
        slice_cfg if isinstance(slice_cfg, MarlbroSliceConfig) else MarlbroSliceConfig.model_validate(slice_cfg)
        for slice_cfg in slice_configs
    )


def _role_names_by_agent_from_slice_configs(
    *,
    num_agents: int,
    slice_configs: Sequence[MarlbroSliceConfig],
) -> list[str]:
    return role_assignments_from_slices(
        num_agents=num_agents,
        slice_roles=((cfg.agent_indices, cfg.loss_suffix) for cfg in slice_configs),
    )


def _slice_widths_match(slice_configs: Sequence[MarlbroSliceConfig]) -> bool:
    return len({len(slice_cfg.agent_indices) for slice_cfg in slice_configs}) == 1


def _resolve_routed_adapter(
    routed_adapter: RoutedAdapterConfig | dict[str, object] | None,
    *,
    num_agents: int,
) -> RoutedAdapterConfig | None:
    if isinstance(routed_adapter, dict):
        routed_adapter_overrides = dict(routed_adapter)
        routed_adapter_overrides.setdefault("num_slots", num_agents)
        routed_adapter = RoutedAdapterConfig.model_validate(routed_adapter_overrides)
    if routed_adapter is not None and not routed_adapter.enabled:
        return None
    return routed_adapter


def _resolve_base_architecture(
    policy_architecture: PolicyArchitecture | None,
    routed_adapter: RoutedAdapterConfig | None,
) -> PolicyArchitecture:
    base_architecture = policy_architecture or CnnSharedCriticConfig()
    if routed_adapter is None:
        return base_architecture
    if not hasattr(base_architecture, "cortex_routed_adapter"):
        raise ValueError(
            "routed_adapter requires policy_architecture to expose cortex_routed_adapter. "
            "Pass an architecture that supports routed adapters."
        )
    if getattr(base_architecture, "cortex_routed_adapter", None) is not None:
        raise ValueError(
            "routed_adapter was provided, but policy_architecture already sets cortex_routed_adapter. "
            "Remove one of them."
        )
    return base_architecture.model_copy(update={"cortex_routed_adapter": routed_adapter})


def _with_agents_per_env_slice(
    policy_architecture: PolicyArchitecture,
    agents_per_env_slice: int,
) -> PolicyArchitecture:
    if hasattr(policy_architecture, "agents_per_env_slice"):
        return policy_architecture.model_copy(update={"agents_per_env_slice": agents_per_env_slice})
    return policy_architecture.model_copy(deep=True)


def _routed_adapter_num_slots(policy_architecture: PolicyArchitecture) -> int | None:
    routed_adapter = getattr(policy_architecture, "cortex_routed_adapter", None)
    if routed_adapter is None or not routed_adapter.enabled:
        return None
    return int(routed_adapter.num_slots)


def _apply_role_conditional_rewards_to_curriculum(curriculum: CurriculumConfig) -> None:
    cc.visit_task_generator_mg_configs(
        curriculum.task_generator,
        lambda env: apply_reward_variants(env, variants=["role_conditional"]),
    )


def _variants_without_role_conditional(
    variants: str | Sequence[str] | None,
) -> list[str] | None:
    mission_variants, reward_variants = split_variants(variants)
    filtered_reward_variants = [variant for variant in reward_variants if variant != "role_conditional"]
    resolved_variants = [variant.name for variant in mission_variants] + filtered_reward_variants
    return resolved_variants or None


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
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] = DEFAULT_MARLBRO_SLICE_CONFIGS,
) -> tools.TrainTool:
    """Build an interleaved role-specialist training tool.

    By default, ``slice_configs`` implement the modulo-style interleaving above.
    If callers override them, the resolved ``agent_indices`` and per-slice role
    encoded by ``loss_suffix`` become the single source of truth for slice
    membership, forced role vibes, and role-conditional reward routing.
    """
    if isinstance(teacher, dict):
        teacher = TeacherConfig.model_validate(teacher)

    resolved_routed_adapter = _resolve_routed_adapter(routed_adapter, num_agents=num_agents)
    effective_slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] = slice_configs
    resolved_slice_configs = resolve_marlbro_slice_configs(effective_slice_configs)
    if (
        resolved_routed_adapter is not None
        and slice_configs is DEFAULT_MARLBRO_SLICE_CONFIGS
        and _slice_widths_match(resolved_slice_configs)
    ):
        resolved_slice_configs = _shared_policy_default_slice_configs()
    resolved_policy_architecture = _resolve_base_architecture(
        policy_architecture=policy_architecture,
        routed_adapter=resolved_routed_adapter,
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

    tt = _cg_train(
        curriculum=curriculum,
        policy_architecture=resolved_policy_architecture,
        teacher=None,
        variants=_variants_without_role_conditional(variants),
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
            architecture=_with_agents_per_env_slice(base_architecture, slice_agent_count),
        )
        for policy_name, slice_agent_count in policy_slice_agents.items()
    }
    for cfg in resolved_slice_configs:
        if cfg.route_slot_ids is None:
            continue
        arch = tt.policy_assets[cfg.policy_name].architecture
        if arch is None:
            raise ValueError(f"Slice '{cfg.name}' route_slot_ids requires a policy architecture")
        num_slots = _routed_adapter_num_slots(arch)
        if num_slots is None:
            raise ValueError(
                f"Slice '{cfg.name}' route_slot_ids requires policy '{cfg.policy_name}' to enable cortex_routed_adapter"
            )
        invalid_slots = [slot_id for slot_id in cfg.route_slot_ids if int(slot_id) >= num_slots]
        if invalid_slots:
            raise ValueError(
                f"Slice '{cfg.name}' route_slot_ids {invalid_slots} are out of range for num_slots={num_slots}"
            )

    role_names_by_agent = _role_names_by_agent_from_slice_configs(
        num_agents=num_agents,
        slice_configs=resolved_slice_configs,
    )
    apply_fixed_role_vibes_to_curriculum(tt.training_env.curriculum, role_names_by_agent)
    _apply_role_conditional_rewards_to_curriculum(tt.training_env.curriculum)
    for simulation in tt.evaluator.simulations:
        apply_fixed_role_vibes(simulation.env, role_names_by_agent)
        apply_reward_variants(simulation.env, variants=["role_conditional"])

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
                losses=[f"ppo_critic_{cfg.loss_suffix}", f"ppo_actor_{cfg.loss_suffix}"],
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
        slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] = DEFAULT_MARLBRO_SLICE_CONFIGS
    else:
        slice_configs = _resolve_named_train_slice_configs(
            miner_slice=miner_slice,
            aligner_slice=aligner_slice,
            scrambler_slice=scrambler_slice,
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


def evaluate(
    policy_uris: str | Sequence[str] | None = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] = DEFAULT_MARLBRO_SLICE_CONFIGS,
) -> tools.EvaluateTool:
    resolved_slice_configs = resolve_marlbro_slice_configs(slice_configs)
    role_names_by_agent = _role_names_by_agent_from_slice_configs(
        num_agents=DEFAULT_NUM_AGENTS,
        slice_configs=resolved_slice_configs,
    )
    tool = _cg_evaluate(policy_uris=policy_uris, variants=_variants_without_role_conditional(variants), layout=layout)
    for simulation in tool.simulations:
        apply_fixed_role_vibes(simulation.env, role_names_by_agent)
        apply_reward_variants(simulation.env, variants=["role_conditional"])
    return tool


def play(
    policy_uri: Optional[str] = None,
    variants: str | Sequence[str] | None = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    slice_configs: Sequence[MarlbroSliceConfig | dict[str, object]] = DEFAULT_MARLBRO_SLICE_CONFIGS,
) -> tools.PlayTool:
    resolved_slice_configs = resolve_marlbro_slice_configs(slice_configs)
    role_names_by_agent = _role_names_by_agent_from_slice_configs(
        num_agents=DEFAULT_NUM_AGENTS,
        slice_configs=resolved_slice_configs,
    )
    tool = _cg_play(policy_uri=policy_uri, variants=_variants_without_role_conditional(variants), layout=layout)
    apply_fixed_role_vibes(tool.sim.env, role_names_by_agent)
    apply_reward_variants(tool.sim.env, variants=["role_conditional"])
    return tool

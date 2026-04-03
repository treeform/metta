"""CogsGuard Coggernaut role-conditioned training recipes.

The default coggernaut entrypoint trains three policies with modulo role groups:
- agent ids 0, 3, 6 -> miner
- agent ids 1, 4, 7 -> aligner
- agent ids 2, 5 -> scrambler

The two-policy helper keeps the same modern obs space, but uses the two-role
miner/aligner split we have been launching on sandbox 3.
"""

from __future__ import annotations

from typing import Optional, Sequence

from cortex.rl.feature_extractors import BoxCNNFeatureExtractorConfig

import metta.rl.curriculum as cc
import metta.tools as tools
from cogames.games.cogs_vs_clips.train.cvc_curriculum import DEFAULT_EVENT_PROFILE, EventProfile
from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants
from metta.agent.policies.default import DefaultPolicyConfig
from metta.agent.policy import PolicyArchitecture
from metta.rl.curriculum.curriculum import CurriculumConfig
from metta.rl.loss.ppo_actor import PPOActorConfig
from metta.rl.loss.ppo_critic import PPOCriticConfig
from metta.rl.policy_assets import PolicyAssetConfig
from metta.rl.training.trajectory_isolation import (
    TrajectoryIsolationConfig,
    TrajectoryIsolationSliceConfig,
)
from metta.sim.simulation_config import SimulationConfig
from metta.tools.utils.auto_config import auto_run_name
from recipes.experiment.cogsguard import (
    DEFAULT_INCLUDE_EVAL_MISSIONS,
    DEFAULT_INCLUDE_FIXED_MAPS,
    DEFAULT_LAYOUT,
    DEFAULT_NUM_AGENTS,
    _CogsGuardLayout,
)
from recipes.experiment.cogsguard import (
    make_env as _cg_make_env,
)
from recipes.experiment.cogsguard import (
    train as _cg_train,
)
from recipes.experiment.cogsguard_roles import (
    ROLE_CONDITIONAL_ROLE_NAMES,
    apply_fixed_role_vibes,
    apply_fixed_role_vibes_to_curriculum,
    modulo_role_assignments,
    role_assignments_from_slices,
)

_DEFAULT_EVENT_PROFILES: list[EventProfile] = [DEFAULT_EVENT_PROFILE]


def _with_role_conditional(variants: str | Sequence[str] | None) -> tuple[str, ...]:
    variant_names = [variants] if isinstance(variants, str) else list(variants or [])
    if "role_conditional" not in variant_names:
        variant_names.append("role_conditional")
    return tuple(variant_names)


def _apply_role_conditional_rewards(curriculum: CurriculumConfig) -> None:
    cc.visit_task_generator_mg_configs(
        curriculum.task_generator,
        lambda env: apply_reward_variants(env, variants=["role_conditional"]),
    )


def build_role_train_tool(
    *,
    run: str | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    variants: str | Sequence[str] | None = ("no_objective",),
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = 1000,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    run_name_prefix: str = "coggernaut_three_roles",
    slice_configs: Sequence[tuple[str, tuple[int, ...], str, str]] = (
        ("miner_slice", (0, 3, 6), "miner_policy", "miner"),
        ("aligner_slice", (1, 4, 7), "aligner_policy", "aligner"),
        ("scrambler_slice", (2, 5), "scrambler_policy", "scrambler"),
    ),
) -> tools.TrainTool:
    if event_profiles is None:
        event_profiles = _DEFAULT_EVENT_PROFILES
    loss_suffixes = [loss_suffix for _, _, _, loss_suffix in slice_configs]
    unsupported_role_names = sorted(set(loss_suffixes) - ROLE_CONDITIONAL_ROLE_NAMES)
    if unsupported_role_names:
        supported_role_names = ", ".join(sorted(ROLE_CONDITIONAL_ROLE_NAMES))
        raise ValueError(
            f"Coggernaut slice loss_suffix values must be supported role names, got {unsupported_role_names}. "
            f"Supported role names: {supported_role_names}"
        )
    role_names_by_agent = role_assignments_from_slices(
        num_agents=num_agents,
        slice_roles=((agent_indices, loss_suffix) for _, agent_indices, _, loss_suffix in slice_configs),
    )

    variants_with_role_conditional = _with_role_conditional(variants)
    variants_without_role_conditional = tuple(
        variant for variant in variants_with_role_conditional if variant != "role_conditional"
    )

    tt = _cg_train(
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        teacher=None,
        variants=variants_without_role_conditional,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
    )

    default_architecture = DefaultPolicyConfig(feature_extractor=BoxCNNFeatureExtractorConfig())
    policy_run_namespace = run or auto_run_name(prefix=run_name_prefix)
    tt.run = policy_run_namespace

    policy_names = list(dict.fromkeys(policy_name for _, _, policy_name, _ in slice_configs))
    tt.policy_assets = {
        policy_name: PolicyAssetConfig(
            run=f"{policy_run_namespace}.{policy_name}",
            architecture=policy_architecture or default_architecture,
        )
        for policy_name in policy_names
    }

    apply_fixed_role_vibes_to_curriculum(tt.training_env.curriculum, role_names_by_agent)
    _apply_role_conditional_rewards(tt.training_env.curriculum)
    for simulation in tt.evaluator.simulations:
        apply_fixed_role_vibes(simulation.env, role_names_by_agent)
        apply_reward_variants(simulation.env, variants=["role_conditional"])

    tt.trainer.losses.losses.pop("ppo_actor", None)
    tt.trainer.losses.losses.pop("ppo_critic", None)
    for loss_suffix in loss_suffixes:
        tt.trainer.losses.add_loss(f"ppo_actor_{loss_suffix}", PPOActorConfig())
        tt.trainer.losses.add_loss(f"ppo_critic_{loss_suffix}", PPOCriticConfig())

    tt.trajectory_isolation = TrajectoryIsolationConfig(
        num_agents_per_env=num_agents,
        slices=[
            TrajectoryIsolationSliceConfig(
                name=slice_name,
                agent_indices=agent_indices,
                env_ratio=1.0,
                policies=[policy_name],
                losses=[f"ppo_critic_{loss_suffix}", f"ppo_actor_{loss_suffix}"],
            )
            for slice_name, agent_indices, policy_name, loss_suffix in slice_configs
        ],
    )

    tt.trainer.total_timesteps = 2_000_000_000

    return tt


def build_two_policy_role_train_tool(
    *,
    run: str | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    variants: str | Sequence[str] | None = ("no_objective",),
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = 1000,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
    run_name_prefix: str = "coggernaut_two_roles",
    slice_configs: Sequence[tuple[str, tuple[int, ...], str, str]] = (
        ("miner_slice", (0, 2, 4, 6), "miner_policy", "miner"),
        ("aligner_slice", (1, 3, 5, 7), "aligner_policy", "aligner"),
    ),
) -> tools.TrainTool:
    return build_role_train_tool(
        run=run,
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
        run_name_prefix=run_name_prefix,
        slice_configs=slice_configs,
    )


def train_two_policy_miner_aligner(
    run: str | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = 1000,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
) -> tools.TrainTool:
    """Two-policy miner/aligner Coggernaut shape with the reference optimizer block."""

    tt = build_two_policy_role_train_tool(
        run=run,
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        variants=("no_objective", "no_clips"),
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
        run_name_prefix="coggernaut_two_policy_miner_aligner",
        slice_configs=(
            ("miner_slice", (0, 2, 4, 6), "miner_policy", "miner"),
            ("aligner_slice", (1, 3, 5, 7), "aligner_policy", "aligner"),
        ),
    )
    tt.trainer.optimizer.learning_rate = 0.00737503357231617
    tt.trainer.optimizer.momentum = 0.9
    tt.trainer.optimizer.weight_decay = 0.01
    tt.trainer.optimizer.eps = 5.0833278919526e-07
    tt.trainer.optimizer.warmup_steps = 1000
    return tt


def play(
    policy_uris: list[str] | None = None,
    variants: str | Sequence[str] | None = ("no_objective", "randomize_spawns", "tin_man"),
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = 1000,
    role_names: Sequence[str] = ("miner", "aligner", "scrambler"),
) -> tools.PlayTool:
    """Interactive play with coggernaut policies."""
    env = _cg_make_env(variants=variants, layout=layout, num_agents=num_agents, max_steps=max_steps)
    role_names_by_agent = modulo_role_assignments(num_agents=num_agents, role_names=role_names)
    apply_fixed_role_vibes(env, role_names_by_agent)
    apply_reward_variants(env, variants=["role_conditional"])
    sim = SimulationConfig(suite="cogsguard", name=f"coggernaut_{layout}", env=env)
    return tools.PlayTool(
        sim=sim,
        policy_uris=policy_uris or [],
        assignments=[agent_index % len(role_names) for agent_index in range(num_agents)],
    )


def train(
    run: str | None = None,
    curriculum: Optional[CurriculumConfig] = None,
    policy_architecture: Optional[PolicyArchitecture] = None,
    variants: str | Sequence[str] | None = ("no_objective", "randomize_spawns"),
    layout: _CogsGuardLayout = DEFAULT_LAYOUT,
    num_agents: int = DEFAULT_NUM_AGENTS,
    max_steps: int = 1000,
    include_eval_missions: bool = DEFAULT_INCLUDE_EVAL_MISSIONS,
    include_fixed_maps: bool = DEFAULT_INCLUDE_FIXED_MAPS,
    max_steps_buckets: Sequence[int] | None = None,
    seed_span: cc.Span | None = None,
    event_profiles: Sequence[EventProfile] | None = None,
) -> tools.TrainTool:
    """CogsGuard Coggernaut: three learnable slices (miner/aligner/scrambler)."""

    return build_role_train_tool(
        run=run,
        curriculum=curriculum,
        policy_architecture=policy_architecture,
        variants=variants,
        layout=layout,
        num_agents=num_agents,
        max_steps=max_steps,
        include_eval_missions=include_eval_missions,
        include_fixed_maps=include_fixed_maps,
        max_steps_buckets=max_steps_buckets,
        seed_span=seed_span,
        event_profiles=event_profiles,
    )

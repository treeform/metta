from collections.abc import Callable

from mettagrid.config.mettagrid_config import MettaGridConfig

from .config_transform import (
    AgentResourceLimitsTransform,
    AnyConfigTransformConfig,
    ConfigTransform,
    ConfigTransformConfig,
    RewardVariantsTransform,
    RoleAssignmentTransform,
    RoleConditionalRewardTransform,
)
from .cooperative_annealing_algorithm import CooperativeAnnealingAlgorithm, CooperativeAnnealingConfig
from .curriculum import Curriculum, CurriculumComponentConfig, CurriculumConfig, CurriculumEnvConfig
from .curriculum_env import CurriculumEnv
from .fictitious_coplay import FictitiousCoplayConfig
from .learning_progress_algorithm import LearningProgressAlgorithm, LearningProgressConfig
from .pool_source import LeaderboardSource, LocalDirectorySource, PoolSource, TrainingRunSource
from .prioritized_regret_algorithm import PrioritizedRegretAlgorithm, PrioritizedRegretConfig
from .regret_learning_progress_algorithm import (
    RegretLearningProgressAlgorithm,
    RegretLearningProgressConfig,
)
from .regret_tracker import RegretTracker
from .stats import BucketAnalyzer, StatsCache
from .task_generator import (
    AnyTaskGeneratorConfig,
    BucketedTaskGenerator,
    CyclicTaskGeneratorSet,
    PolicyPoolGenerator,
    SingleTaskGenerator,
    Span,
    StaticTransformSetGenerator,
    TaskGenerator,
    TaskGeneratorBase,
    TaskGeneratorConfig,
    TaskGeneratorSet,
    TransformingTaskGenerator,
)
from .task_tracker import TaskTracker
from .types import CurriculumAlgorithm, CurriculumAlgorithmConfig, CurriculumTask, GeneratedTask, TaskMetrics

# Lazy imports to avoid circular dependency with metta.rl.training
# curriculum_component imports TrainerComponent -> metta.rl.training -> metta.rl.curriculum
_LAZY_IMPORTS = {
    "CurriculumComponent": ".curriculum_component",
    "PolicyPoolComponent": ".curriculum_component",
}


def __getattr__(name: str):
    if name in _LAZY_IMPORTS:
        import importlib  # noqa: PLC0415

        module = importlib.import_module(_LAZY_IMPORTS[name], __package__)
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "ConfigTransform",
    "ConfigTransformConfig",
    "AnyConfigTransformConfig",
    "RoleAssignmentTransform",
    "RoleConditionalRewardTransform",
    "AgentResourceLimitsTransform",
    "RewardVariantsTransform",
    "Curriculum",
    "CurriculumAlgorithm",
    "CurriculumAlgorithmConfig",
    "CurriculumConfig",
    "CurriculumComponentConfig",
    "CurriculumEnvConfig",
    "CurriculumTask",
    "GeneratedTask",
    "TaskMetrics",
    "CurriculumComponent",
    "PolicyPoolComponent",
    "FictitiousCoplayConfig",
    "LearningProgressAlgorithm",
    "LearningProgressConfig",
    "PrioritizedRegretAlgorithm",
    "PrioritizedRegretConfig",
    "RegretLearningProgressAlgorithm",
    "RegretLearningProgressConfig",
    "RegretTracker",
    "CooperativeAnnealingAlgorithm",
    "CooperativeAnnealingConfig",
    "StatsCache",
    "BucketAnalyzer",
    "TaskTracker",
    "TaskGenerator",
    "TaskGeneratorBase",
    "TaskGeneratorConfig",
    "AnyTaskGeneratorConfig",
    "SingleTaskGenerator",
    "TaskGeneratorSet",
    "CyclicTaskGeneratorSet",
    "BucketedTaskGenerator",
    "TransformingTaskGenerator",
    "StaticTransformSetGenerator",
    "PolicyPoolGenerator",
    "Span",
    "PoolSource",
    "LeaderboardSource",
    "TrainingRunSource",
    "LocalDirectorySource",
    "bucketed",
    "single_task",
    "merge",
    "env_curriculum",
    "visit_task_generator_mg_configs",
    "fcp",
    "policy_pool",
    "reward_variants",
    "transforms_curriculum",
    "CurriculumEnv",
]


def single_task(mg_config: MettaGridConfig) -> SingleTaskGenerator.Config:
    """Create a `SingleTaskGenerator.Config` from a `MettaGridConfig`."""
    return SingleTaskGenerator.Config(mg_config=mg_config.model_copy(deep=True))


def bucketed(mg_config: MettaGridConfig) -> BucketedTaskGenerator.Config:
    """Create a `BucketedTaskGenerator.Config` from a `MettaGridConfig`."""
    return BucketedTaskGenerator.Config.from_mg(mg_config.model_copy(deep=True))


def merge(task_generator_configs: list[AnyTaskGeneratorConfig]) -> TaskGeneratorSet.Config:
    """Merge configs into a `TaskGeneratorSet.Config`."""
    return TaskGeneratorSet.Config(task_generators=task_generator_configs, weights=[1.0] * len(task_generator_configs))


def env_curriculum(mg_config: MettaGridConfig) -> CurriculumEnvConfig:
    """Create a curriculum configuration from an MettaGridConfig."""
    return CurriculumEnvConfig(task_generator=SingleTaskGenerator.Config(mg_config=mg_config))


def visit_task_generator_mg_configs(
    task_generator_config: AnyTaskGeneratorConfig,
    visitor: Callable[[MettaGridConfig], None],
) -> None:
    """Apply a visitor to each fixed MettaGridConfig leaf in a task generator config tree."""
    if isinstance(task_generator_config, SingleTaskGenerator.Config):
        visitor(task_generator_config.mg_config)
        return

    if isinstance(task_generator_config, (TaskGeneratorSet.Config, CyclicTaskGeneratorSet.Config)):
        for child in task_generator_config.task_generators:
            visit_task_generator_mg_configs(child, visitor)
        return

    if isinstance(task_generator_config, BucketedTaskGenerator.Config):
        visit_task_generator_mg_configs(task_generator_config.child_generator_config, visitor)
        return

    if isinstance(task_generator_config, TransformingTaskGenerator.Config):
        visit_task_generator_mg_configs(task_generator_config.child, visitor)
        return

    raise TypeError(f"{type(task_generator_config).__name__} does not expose fixed MettaGridConfig leaves")


def fcp(target_policy: str, pool_sources: list[PoolSource]) -> FictitiousCoplayConfig:
    """Create a FictitiousCoplayConfig for fictitious co-play."""
    return FictitiousCoplayConfig(target_policy=target_policy, pool_sources=pool_sources)


def policy_pool(initial_uris: list[str] | None = None) -> PolicyPoolGenerator.Config:
    """Create a PolicyPoolGenerator.Config for FCP."""
    return PolicyPoolGenerator.Config(initial_uris=initial_uris or [])


def reward_variants(variants: list[str]) -> RewardVariantsTransform.Config:
    """Create a RewardVariantsTransform.Config."""
    return RewardVariantsTransform.Config(variants=variants)


def transforms_curriculum(transforms: list[AnyConfigTransformConfig]) -> CurriculumEnvConfig:
    """Create a CurriculumEnvConfig whose task generator produces a fixed set of ConfigTransforms.

    Sugar for per-bucket curricula that always apply the same transforms.
    """
    return CurriculumEnvConfig(
        task_generator=StaticTransformSetGenerator.Config(transforms=transforms),
        num_active_tasks=1,
    )

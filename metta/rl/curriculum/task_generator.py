from __future__ import annotations

import logging
import random
from abc import abstractmethod
from typing import Annotated, Any, ClassVar, Sequence, TypeVar, runtime_checkable

from pydantic import (
    ConfigDict,
    Field,
    SerializeAsAny,
    WrapValidator,
    field_validator,
    model_serializer,
)
from typing_extensions import Generic, Protocol

from metta.rl.curriculum.types import GeneratedTask
from mettagrid.base_config import Config
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.util.module import load_symbol

logger = logging.getLogger(__name__)

TTaskGenerator = TypeVar("TTaskGenerator", bound="TaskGeneratorBase")


class TaskGeneratorConfig(Config, Generic[TTaskGenerator]):
    """Base configuration for TaskGenerator.

    Subclasses *optionally* know which TaskGenerator they build via `_generator_cls`
    (auto-filled when nested inside a TaskGenerator subclass).
    """

    _generator_cls: ClassVar[type[TTaskGenerator] | None] = None  # type: ignore[misc]

    # pydantic configuration
    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
    )

    label: str | None = Field(default=None, description="Label for the task generator")

    overrides: dict[str, Any] = Field(
        default_factory=dict, description="Overrides to apply as dict with dot-separated keys"
    )

    def create(self) -> TTaskGenerator:
        """Instantiate the bound TaskGenerator.

        Subclasses nested under a TaskGenerator automatically bind `_generator_cls`.
        If you define a standalone Config subclass, either set `_generator_cls`
        on the class or override `create()`.
        """
        return self.generator_cls()(self)  # type: ignore[call-arg]

    @classmethod
    def generator_cls(cls) -> type[TTaskGenerator]:
        if cls._generator_cls is None:
            raise TypeError(
                f"{cls.__name__} is not bound to a TaskGenerator; "
                f"either define it nested under the generator or set `_generator_cls`."
            )
        return cls._generator_cls

    def to_curriculum(self, num_active_tasks: int = 16, algorithm_config=None):
        """Create a CurriculumEnvConfig from this TaskGeneratorConfig."""
        # Local imports for slow loading (>1 sec each) modules
        # Importing these two configs would ideally not require importing these
        # full modules. Anyone reading this is encouraged to fix.
        from metta.rl.curriculum.curriculum import CurriculumEnvConfig  # noqa: PLC0415
        from metta.rl.curriculum.learning_progress_algorithm import LearningProgressConfig  # noqa: PLC0415

        if algorithm_config is None:
            algorithm_config = LearningProgressConfig()

        return CurriculumEnvConfig(
            task_generator=self, num_active_tasks=num_active_tasks, algorithm_config=algorithm_config
        )

    @model_serializer(mode="wrap")
    def _serialize_with_type(self, handler):
        """Ensure YAML/JSON dumps always include a 'type' with a nice FQCN."""
        data = handler(self)  # dict of the model's fields
        typ_cls: type[Any] = self._generator_cls or self.__class__
        # Prefer the *generator* class if known, fall back to the config class
        type_str = f"{typ_cls.__module__}.{typ_cls.__name__}"
        return {"type": type_str, **data}


@runtime_checkable
class TaskGenerator(Protocol):
    """Protocol for task generators. Only requires get_task()."""

    def get_task(self, task_id: int) -> GeneratedTask: ...


def _auto_bind_config(cls: type) -> None:
    """Bind a TaskGeneratorBase subclass's nested Config to it."""
    if hasattr(cls, "Config"):
        cls.Config._generator_cls = cls  # type: ignore[assignment]


class TaskGeneratorBase:
    """Concrete base class for task generators with deterministic seeding.

    Provides get_task(task_id) with seeded RNG, override application, and
    auto-binding of nested Config classes.
    """

    Config: ClassVar[type[TaskGeneratorConfig[Any]]]

    def __init__(self, config: TaskGeneratorConfig):
        self._config = config
        self._overrides = config.overrides
        self._last_bucket_values: dict[str, Any] = {}

    def get_task(self, task_id: int) -> GeneratedTask:
        """Generate a task using task_id as seed."""
        rng = random.Random()
        rng.seed(task_id)
        result = self._generate_task(task_id, rng)
        if not isinstance(result, GeneratedTask):
            result = GeneratedTask(config=result)
        config = self._apply_overrides(result.config, self._config.overrides)
        return GeneratedTask(config=config, bucket_values=result.bucket_values)

    @abstractmethod
    def _generate_task(self, task_id: int, rng: random.Random) -> Any:
        """Generate a task with the given task_id and RNG.

        Subclasses return either a raw config or a GeneratedTask.
        If a raw config is returned, get_task() wraps it automatically.
        """
        raise NotImplementedError

    def _apply_overrides(self, config: Any, overrides: dict[str, Any]) -> Any:
        """Apply overrides to a config using dot-separated keys."""
        if not overrides:
            return config
        config.update(overrides)
        return config


################################################################################
# SingleTaskGenerator
################################################################################
class SingleTaskGenerator(TaskGeneratorBase):
    """TaskGenerator that always returns the same MettaGridConfig."""

    class Config(TaskGeneratorConfig["SingleTaskGenerator"]):
        """Configuration for SingleTaskGenerator."""

        mg_config: MettaGridConfig = Field(description="The environment configuration to always return")

    def __init__(self, config: "SingleTaskGenerator.Config"):
        super().__init__(config)
        self._config = config

    def _generate_task(self, task_id: int, rng: random.Random) -> MettaGridConfig:
        return self._config.mg_config.model_copy(deep=True)


_auto_bind_config(SingleTaskGenerator)


################################################################################
# TaskGeneratorSet
################################################################################
class TaskGeneratorSet(TaskGeneratorBase):
    """TaskGenerator that contains a list of TaskGenerators with weights.

    When get_task() is called, rng is initialized with seed, then we sample
    from the list by weight and return child.get_task().
    """

    class Config(TaskGeneratorConfig["TaskGeneratorSet"]):
        """Configuration for TaskGeneratorSet."""

        task_generators: list[AnyTaskGeneratorConfig] = Field(
            default_factory=list, description="Task generator configurations to sample from"
        )
        weights: list[float] = Field(default_factory=list, description="Weights for sampling each task generator")

        @field_validator("task_generators")
        @classmethod
        def validate_task_generators(cls, v):
            """Ensure at least one task generator is provided."""
            if not v:
                raise ValueError("TaskGeneratorSet must have at least one task generator")
            return v

        @field_validator("weights")
        @classmethod
        def validate_weights(cls, v, info):
            """Ensure weights are positive."""
            if any(w <= 0 for w in v):
                raise ValueError("All weights must be positive")
            task_gens = info.data.get("task_generators", [])
            if v and len(v) != len(task_gens):
                raise ValueError("Number of weights must match number of task generator configs")
            return v

        def add(self, task_generator: AnyTaskGeneratorConfig, weight: float = 1.0) -> "TaskGeneratorSet.Config":
            """Add a task generator to the set with a weight."""
            self.task_generators.append(task_generator)
            self.weights.append(weight)
            return self

    def __init__(self, config: "TaskGeneratorSet.Config"):
        super().__init__(config)
        self._config = config
        self._sub_task_generators = [gen_config.create() for gen_config in self._config.task_generators]
        self._weights = self._config.weights if self._config.weights else [1.0] * len(self._sub_task_generators)

    def _generate_task(self, task_id: int, rng: random.Random) -> GeneratedTask:
        if not self._sub_task_generators:
            raise ValueError("TaskGeneratorSet has no task generators to sample from")
        chosen_generator = rng.choices(self._sub_task_generators, weights=self._weights)[0]
        return chosen_generator.get_task(task_id)


_auto_bind_config(TaskGeneratorSet)


################################################################################
# CyclicTaskGeneratorSet
################################################################################
class CyclicTaskGeneratorSet(TaskGeneratorBase):
    """TaskGenerator that deterministically maps task_id -> sub-generator by cycling.

    Unlike TaskGeneratorSet (which samples a sub-generator stochastically based on RNG seeded
    by task_id), this generator guarantees that distinct consecutive task_ids map to distinct
    generators when the number of generators is >= 2.
    """

    class Config(TaskGeneratorConfig["CyclicTaskGeneratorSet"]):
        task_generators: list[AnyTaskGeneratorConfig] = Field(
            default_factory=list, description="Task generator configurations to cycle through"
        )

        @field_validator("task_generators")
        @classmethod
        def validate_task_generators(cls, v):
            if not v:
                raise ValueError("CyclicTaskGeneratorSet must have at least one task generator")
            return v

        def add(self, task_generator: AnyTaskGeneratorConfig) -> "CyclicTaskGeneratorSet.Config":
            self.task_generators.append(task_generator)
            return self

    def __init__(self, config: "CyclicTaskGeneratorSet.Config"):
        super().__init__(config)
        self._config = config
        self._sub_task_generators = [gen_config.create() for gen_config in self._config.task_generators]

    def _generate_task(self, task_id: int, rng: random.Random) -> GeneratedTask:
        if not self._sub_task_generators:
            raise ValueError("CyclicTaskGeneratorSet has no task generators")
        chosen_generator = self._sub_task_generators[task_id % len(self._sub_task_generators)]
        return chosen_generator.get_task(task_id)


_auto_bind_config(CyclicTaskGeneratorSet)


################################################################################
# BucketedTaskGenerator
################################################################################
class Span(Config):
    """A range of values with minimum and maximum bounds."""

    range_min: float | int = Field(description="Range minimum")
    range_max: float | int = Field(description="Range maximum")

    def __init__(self, range_min: float | int | None = None, range_max: float | int | None = None, **kwargs):
        """Initialize Span with positional arguments or keyword arguments."""
        if range_min is not None and range_max is not None:
            # Called with positional arguments
            super().__init__(range_min=range_min, range_max=range_max, **kwargs)
        else:
            # Called with keyword arguments (normal Pydantic behavior)
            super().__init__(**kwargs)

    @field_validator("range_max")
    @classmethod
    def validate_range(cls, v, info):
        """Ensure range_min is less than range_max."""
        range_min = info.data.get("range_min")
        if range_min is not None and range_min >= v:
            raise ValueError("range_min must be less than range_max")
        return v

    def __str__(self) -> str:
        return f"{self.range_min}-{self.range_max}"


def _get_bucket_value(bucket_values: Sequence[int | float | str | Span], rng: random.Random) -> Any:
    """Sample a single value from a bucket, expanding Span ranges."""
    bucket_value = rng.choice(bucket_values)

    if isinstance(bucket_value, Span):
        min_val, max_val = bucket_value.range_min, bucket_value.range_max
        if isinstance(min_val, int) and isinstance(max_val, int):
            bucket_value = rng.randint(min_val, max_val)
        elif isinstance(min_val, (int, float)) and isinstance(max_val, (int, float)):
            bucket_value = rng.uniform(min_val, max_val)
    return bucket_value


class BucketedTaskGenerator(TaskGeneratorBase):
    """TaskGenerator that picks values from buckets and applies them as overrides to a child generator.

    When get_task() is called:
    1. Sample a value from each bucket
    2. Call the child TaskGenerator's get_task()
    3. Apply the sampled bucket values as overrides to the returned MettaGridConfig
    """

    class Config(TaskGeneratorConfig["BucketedTaskGenerator"]):
        """Configuration for BucketedTaskGenerator."""

        child_generator_config: AnyTaskGeneratorConfig = Field(description="Child task generator configuration")
        buckets: dict[str, Sequence[int | float | str | Span]] = Field(
            default_factory=dict, description="Buckets for sampling, keys are config paths"
        )

        def add_bucket(self, path: str, values: Sequence[int | float | str | Span]) -> "BucketedTaskGenerator.Config":
            """Add a bucket of values for a specific configuration path."""
            assert path not in self.buckets, f"Bucket {path} already exists"
            self.buckets[path] = values
            return self

        @classmethod
        def from_mg(cls, mg_config: MettaGridConfig) -> "BucketedTaskGenerator.Config":
            """Create a BucketedTaskGenerator.Config from an MettaGridConfig."""
            return cls(child_generator_config=SingleTaskGenerator.Config(mg_config=mg_config))

    def __init__(self, config: "BucketedTaskGenerator.Config"):
        super().__init__(config)
        self._config = config
        assert config.buckets, "Buckets must be non-empty"
        self._child_generator = config.child_generator_config.create()

    def _generate_task(self, task_id: int, rng: random.Random) -> GeneratedTask:
        """Generate task by calling child generator then applying bucket overrides."""
        overrides = {}
        for key, bucket_values in self._config.buckets.items():
            overrides[key] = _get_bucket_value(bucket_values, rng)

        child_result = self._child_generator.get_task(task_id)
        mg_config = self._apply_overrides(child_result.config, overrides)

        # Merge child bucket values with ours (ours take precedence)
        merged = {**child_result.bucket_values, **overrides}
        return GeneratedTask(config=mg_config, bucket_values=merged)


_auto_bind_config(BucketedTaskGenerator)


################################################################################
# TransformingTaskGenerator
################################################################################
class TransformingTaskGenerator(TaskGeneratorBase):
    """TaskGenerator that applies a pipeline of ConfigTransforms to a child generator's output.

    Composes env-level transforms (reward variants, etc.) on top of any
    child task generator.
    """

    class Config(TaskGeneratorConfig["TransformingTaskGenerator"]):
        child: AnyTaskGeneratorConfig = Field(description="Child task generator to wrap")
        transforms: list["AnyConfigTransformConfig"] = Field(
            default_factory=list, description="Config transforms to apply in order"
        )

    def __init__(self, config: "TransformingTaskGenerator.Config"):
        super().__init__(config)
        self._config = config
        self._child_generator = config.child.create()

        from metta.rl.curriculum.config_transform import ConfigTransform  # noqa: PLC0415

        self._transforms: list[ConfigTransform] = [t.create() for t in config.transforms]

    def _generate_task(self, task_id: int, rng: random.Random) -> GeneratedTask:
        child_result = self._child_generator.get_task(task_id)
        config = child_result.config.model_copy(deep=True)
        for transform in self._transforms:
            config = transform.apply(config, rng)
        return GeneratedTask(config=config, bucket_values=child_result.bucket_values)

    def get_transform(self, cls: type) -> Any:
        """Find the first transform of the given type."""
        for t in self._transforms:
            if isinstance(t, cls):
                return t
        raise KeyError(f"No transform of type {cls.__name__} found")


_auto_bind_config(TransformingTaskGenerator)


################################################################################
# StaticTransformSetGenerator
################################################################################
class StaticTransformSetGenerator(TaskGeneratorBase):
    """TaskGenerator that always returns a fixed list of ConfigTransformConfigs as the task config.

    Used by per-bucket curricula to produce a static set of agent-scoped transforms.
    """

    class Config(TaskGeneratorConfig["StaticTransformSetGenerator"]):
        transforms: list["AnyConfigTransformConfig"] = Field(
            default_factory=list, description="Fixed set of config transforms to return"
        )

    def __init__(self, config: "StaticTransformSetGenerator.Config"):
        super().__init__(config)
        self._config = config

    def _generate_task(self, task_id: int, rng: random.Random) -> GeneratedTask:
        return GeneratedTask(config=list(self._config.transforms))

    def _apply_overrides(self, config: Any, overrides: dict[str, Any]) -> Any:
        return config  # Transform lists don't support overrides


_auto_bind_config(StaticTransformSetGenerator)


################################################################################
# PolicyPoolGenerator
################################################################################
class PolicyPoolGenerator(TaskGeneratorBase):
    """Produces checkpoint URIs from a pool.

    The pool is populated externally by PoolSources via add_checkpoint().
    URIs are stored in insertion order — LeaderboardSource returns them
    sorted by rank, so pool index 0 is the top-ranked policy.
    """

    class Config(TaskGeneratorConfig["PolicyPoolGenerator"]):
        """Configuration for PolicyPoolGenerator."""

        initial_uris: list[str] = Field(default_factory=list, description="Initial checkpoint URIs to populate pool")

    def __init__(self, config: "PolicyPoolGenerator.Config"):
        super().__init__(config)
        self._pool: list[str] = list(config.initial_uris)

    def add_checkpoint(self, uri: str) -> None:
        if uri not in self._pool:
            self._pool.append(uri)

    @property
    def pool_size(self) -> int:
        return len(self._pool)

    def _generate_task(self, task_id: int, rng: random.Random) -> GeneratedTask:
        if not self._pool:
            return GeneratedTask(config="")
        idx = rng.randrange(len(self._pool))
        return GeneratedTask(config=self._pool[idx], bucket_values={"pool_rank": idx})

    def _apply_overrides(self, config: Any, overrides: dict[str, Any]) -> Any:
        return config  # URIs don't support overrides


_auto_bind_config(PolicyPoolGenerator)


def _validate_open_task_generator(v: Any, handler):
    """Accepts any of:
    - a TaskGeneratorConfig instance (already specific)
    - a dict with {"type": "<FQCN-of-TaskGenerator-or-Config>", ...params...}
    - anything else -> let the default handler try (will error if invalid)
    """
    if isinstance(v, TaskGeneratorConfig):
        return v

    if isinstance(v, dict):
        t = v.get("type")
        if t is None:
            # try default handler first (e.g., if the default type is already implied)
            return handler(v)

        # Import the symbol named in 'type'
        target = load_symbol(t) if isinstance(t, str) else t
        data = {k: value for k, value in v.items() if k != "type"}

        # If it's a Generator, use its nested Config
        if isinstance(target, type) and issubclass(target, TaskGeneratorBase):
            cfg_model = getattr(target, "Config", None)
            if not (isinstance(cfg_model, type) and issubclass(cfg_model, TaskGeneratorConfig)):
                raise TypeError(f"{target.__name__} must define a nested class Config(TaskGeneratorConfig).")

            return cfg_model.model_validate(data)

        # If it's already a Config subclass, validate with it directly
        if isinstance(target, type) and issubclass(target, TaskGeneratorConfig):
            return target.model_validate(data)

        raise TypeError(
            f"'type' must point to a TaskGenerator subclass or a TaskGeneratorConfig subclass; got {target!r}"
        )

    # Fallback to the normal validator (will raise a decent error)
    return handler(v)


AnyTaskGeneratorConfig = SerializeAsAny[
    Annotated[TaskGeneratorConfig[Any], WrapValidator(_validate_open_task_generator)]
]


# Resolve forward references for TransformingTaskGenerator and StaticTransformSetGenerator
# ruff: noqa: E402
from metta.rl.curriculum.config_transform import AnyConfigTransformConfig  # noqa: F401

TransformingTaskGenerator.Config.model_rebuild()
StaticTransformSetGenerator.Config.model_rebuild()

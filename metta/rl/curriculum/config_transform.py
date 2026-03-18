"""Composable config transforms that modify MettaGridConfig.

ConfigTransform is the unified protocol for both env-scoped transforms
(reward variants) and agent-scoped transforms (role assignment, resource
limits). Agent-scoped transforms receive an ``agent_range`` from the
caller; env-scoped transforms receive ``None``.
"""

from __future__ import annotations

import random
from typing import Annotated, Any, ClassVar, Protocol, runtime_checkable

from pydantic import ConfigDict, Field, SerializeAsAny, WrapValidator, model_serializer

from mettagrid.base_config import Config
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.util.module import load_symbol

_ROLE_ORDER: tuple[str, ...] = ("miner", "aligner", "scrambler", "scout")


@runtime_checkable
class ConfigTransform(Protocol):
    """Structural interface for composable config transforms.

    Env-scoped transforms (reward variants) receive ``agent_range=None``.
    Agent-scoped transforms (role assignment, resource limits) receive a
    ``range`` from the caller.
    """

    def apply(
        self, config: MettaGridConfig, rng: random.Random, agent_range: range | None = None
    ) -> MettaGridConfig: ...


class ConfigTransformConfig(Config):
    """Base configuration for ConfigTransform.

    Subclasses nested inside a transform class are auto-bound via
    ``_auto_bind_config()``.
    """

    _transform_cls: ClassVar[type | None] = None

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="forbid",
        validate_assignment=True,
        populate_by_name=True,
    )

    @classmethod
    def _register_transform_cls(cls, transform_cls: type) -> None:
        cls._transform_cls = transform_cls

    def create(self) -> ConfigTransform:
        cls = self._transform_cls
        if cls is None:
            raise TypeError(
                f"{type(self).__name__} is not bound to a transform; "
                f"call _register_transform_cls() or nest the Config inside the transform class."
            )
        return cls(self)

    @model_serializer(mode="wrap")
    def _serialize_with_type(self, handler):
        data = handler(self)
        typ_cls: type[Any] = self._transform_cls or self.__class__
        type_str = f"{typ_cls.__module__}.{typ_cls.__name__}"
        return {"type": type_str, **data}


def _auto_bind_config(cls: type) -> None:
    """If *cls* has a nested ``Config(ConfigTransformConfig)``, bind it."""
    cfg = getattr(cls, "Config", None)
    if cfg is not None and isinstance(cfg, type) and issubclass(cfg, ConfigTransformConfig):
        cfg._register_transform_cls(cls)


# ---------------------------------------------------------------------------
# Env-scoped transforms
# ---------------------------------------------------------------------------


class RewardVariantsTransform:
    """Applies reward variants (milestones, credit, etc.) to a MettaGridConfig."""

    class Config(ConfigTransformConfig):
        variants: list[str] = Field(
            default_factory=list,
            description="Reward variants to apply (e.g., 'milestones', 'credit')",
        )

    def __init__(self, config: RewardVariantsTransform.Config):
        self._config = config

    def apply(self, config: MettaGridConfig, rng: random.Random, agent_range: range | None = None) -> MettaGridConfig:
        if self._config.variants:
            from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants  # noqa: PLC0415

            apply_reward_variants(config, variants=self._config.variants)
        return config


_auto_bind_config(RewardVariantsTransform)


# ---------------------------------------------------------------------------
# Agent-scoped transforms
# ---------------------------------------------------------------------------


class RoleAssignmentTransform:
    """Assign explicit role_ids and vibes to agents in a slice."""

    class Config(ConfigTransformConfig):
        role_ids: list[int] = Field(min_length=1)

    def __init__(self, config: RoleAssignmentTransform.Config):
        self._config = config

    def apply(self, config: MettaGridConfig, rng: random.Random, agent_range: range | None = None) -> MettaGridConfig:
        assert agent_range is not None, "RoleAssignmentTransform requires agent_range"
        from mettagrid.config.game_value import inv  # noqa: PLC0415

        agents = config.game.agents
        role_ids = self._config.role_ids
        if len(agent_range) != len(role_ids):
            raise ValueError(
                f"RoleAssignmentTransform: agent_range has {len(agent_range)} agents "
                f"but role_ids has {len(role_ids)} entries"
            )

        role_id_item = "role_id"
        if role_id_item not in config.game.resource_names:
            config.game.resource_names = [*config.game.resource_names, role_id_item]

        global_obs = list(config.game.obs.global_obs.obs)
        role_obs_token = inv(f"agent.{role_id_item}")
        if role_obs_token not in global_obs:
            global_obs.append(role_obs_token)
            config.game.obs.global_obs.obs = global_obs

        config.game.actions.change_vibe.enabled = False

        vibe_id_by_name = {name: idx for idx, name in enumerate(config.game.vibe_names)}
        for i, role_id in zip(agent_range, role_ids, strict=True):
            agent_cfg = agents[i]
            role_name = _ROLE_ORDER[int(role_id) % len(_ROLE_ORDER)]
            role_vibe = vibe_id_by_name.get(role_name)
            agent_cfg.inventory.initial = {**agent_cfg.inventory.initial, role_id_item: role_id}
            if role_vibe is not None:
                agent_cfg.vibe = role_vibe

        return config


_auto_bind_config(RoleAssignmentTransform)


class RoleConditionalRewardTransform:
    """Apply role_conditional reward variants scoped to agents in range."""

    class Config(ConfigTransformConfig):
        pass

    def __init__(self, config: RoleConditionalRewardTransform.Config):
        self._config = config

    def apply(self, config: MettaGridConfig, rng: random.Random, agent_range: range | None = None) -> MettaGridConfig:
        assert agent_range is not None, "RoleConditionalRewardTransform requires agent_range"
        from cogames.games.cogs_vs_clips.train.reward_variants import apply_reward_variants  # noqa: PLC0415

        apply_reward_variants(config, variants=["role_conditional"])
        return config


_auto_bind_config(RoleConditionalRewardTransform)


class AgentResourceLimitsTransform:
    """Set agent inventory limits and object overrides for agents in a slice."""

    class Config(ConfigTransformConfig):
        resource_limits: dict[str, int] = Field(default_factory=dict)
        object_overrides: dict[str, dict[str, int]] = Field(default_factory=dict)

    def __init__(self, config: AgentResourceLimitsTransform.Config):
        self._config = config

    def apply(self, config: MettaGridConfig, rng: random.Random, agent_range: range | None = None) -> MettaGridConfig:
        assert agent_range is not None, "AgentResourceLimitsTransform requires agent_range"
        from mettagrid.config.mettagrid_config import ResourceLimitsConfig  # noqa: PLC0415

        for i in agent_range:
            agent_cfg = config.game.agents[i]
            for resource_name, limit_max in self._config.resource_limits.items():
                if resource_name in agent_cfg.inventory.limits:
                    agent_cfg.inventory.limits[resource_name].max = limit_max
                else:
                    agent_cfg.inventory.limits[resource_name] = ResourceLimitsConfig(
                        resources=[resource_name], max=limit_max
                    )

        for object_pattern, overrides in self._config.object_overrides.items():
            for object_name, object_cfg in config.game.objects.items():
                if object_name.endswith(object_pattern) or object_name == object_pattern:
                    for resource_name, value in overrides.items():
                        object_cfg.inventory.initial[resource_name] = value

        return config


_auto_bind_config(AgentResourceLimitsTransform)


# ---------------------------------------------------------------------------
# Open discriminated union
# ---------------------------------------------------------------------------


def _validate_open_config_transform(v: Any, handler):
    """Validates config transform configs, supporting discriminated union via 'type' field."""
    if isinstance(v, ConfigTransformConfig):
        return v

    if isinstance(v, dict):
        t = v.get("type")
        if t is None:
            return handler(v)

        target = load_symbol(t) if isinstance(t, str) else t

        if isinstance(target, type) and not issubclass(target, ConfigTransformConfig):
            cfg_model = getattr(target, "Config", None)
            if isinstance(cfg_model, type) and issubclass(cfg_model, ConfigTransformConfig):
                data = {k: vv for k, vv in v.items() if k != "type"}
                return cfg_model.model_validate(data)
            raise TypeError(f"'type' must point to a class with a nested Config(ConfigTransformConfig); got {target!r}")

        if isinstance(target, type) and issubclass(target, ConfigTransformConfig):
            data = {k: vv for k, vv in v.items() if k != "type"}
            return target.model_validate(data)

        raise TypeError(f"'type' must point to a transform class or ConfigTransformConfig subclass; got {target!r}")

    return handler(v)


AnyConfigTransformConfig = SerializeAsAny[
    Annotated[ConfigTransformConfig, WrapValidator(_validate_open_config_transform)]
]

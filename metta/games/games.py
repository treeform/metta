"""Game registry. Each game registers itself on import."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Sequence

from mettagrid.config.mettagrid_config import MettaGridConfig

GAMES: dict[str, dict[str, Any]] = {}


def register(
    name: str,
    mission_class: type,
    *,
    parse_variants: Callable[[list[str]], list] | None = None,
    policy_uri: str | None = None,
    policy_packages: Sequence[str] | None = None,
) -> None:
    """Register a game. Mission class must have create(num_agents, max_steps) -> mission."""
    GAMES[name] = {
        "mission_class": mission_class,
        "parse_variants": parse_variants,
        "policy_uri": policy_uri,
        "policy_packages": list(policy_packages or []),
    }


def make_game(
    game: str,
    num_agents: int = 40,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | None = None,
    **kwargs: Any,
) -> MettaGridConfig:
    """Create a game environment by name. Use cogs=N to set num_agents."""
    if game not in GAMES:
        raise ValueError(f"Unknown game {game!r}. Available: {list(GAMES)}")
    n = cogs if cogs is not None else num_agents
    info = GAMES[game]
    mission_cls = info["mission_class"]
    if max_steps is None:
        field = mission_cls.model_fields.get("max_steps")
        max_steps = field.default if field is not None else 10000
        if callable(max_steps):
            max_steps = max_steps()
    requested_variant_names: list[str] = []
    seen_variant_names: set[str] = set()
    for raw_name in variants or []:
        if not isinstance(raw_name, str):
            raise TypeError(f"Game variants must be strings, got {type(raw_name).__name__}")
        name = raw_name.strip()
        if not name or name in seen_variant_names:
            continue
        seen_variant_names.add(name)
        requested_variant_names.append(name)
    mission = mission_cls.create(n, max_steps)
    if requested_variant_names:
        if info.get("parse_variants"):
            mission = mission.with_variants(info["parse_variants"](requested_variant_names))
        else:
            mission = mission.with_variants(requested_variant_names)
    env = mission.make_env()
    for name in requested_variant_names:
        env.label += f".{name}"
    # Variants may override max_steps (e.g. multi_year); honour the caller's explicit value.
    env.game.max_steps = max_steps
    return env


# Import games to trigger self-registration.
#
# Some published compat overlays intentionally pin older cogames/mettagrid packages.
# Those older packages may not satisfy optional game integrations like diplomacy,
# hunger, or overcogged, so keep unrelated training recipes loadable when that
# import surface is unavailable.
try:
    from metta.games.diplomacy import game as _diplomacy  # noqa: E402, F401
except ImportError:
    pass
try:
    from metta.games.hunger import game as _hunger_game  # noqa: E402, F401
except ImportError:
    pass

try:
    from metta.games.overcogged import game as _overcogged_game  # noqa: E402, F401
except ImportError:
    pass

try:
    from metta.games.territories import game as _territories  # noqa: E402, F401
except ImportError:
    pass

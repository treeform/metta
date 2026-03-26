"""Context and state snapshot for Slanky policy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from .entity_map import EntityMap
    from .navigator import Navigator
    from .trace import TraceLog


@dataclass
class StateSnapshot:
    """Rebuilt every tick from observation tokens. Observation is source of truth."""

    position: tuple[int, int] = (0, 0)

    # Inventory
    carbon: int = 0
    oxygen: int = 0
    germanium: int = 0
    silicon: int = 0
    heart: int = 0
    influence: int = 0
    hp: int = 100
    energy: int = 100

    # Gear flags
    miner_gear: bool = False
    scout_gear: bool = False
    aligner_gear: bool = False
    scrambler_gear: bool = False

    # Vibe
    vibe: str = "default"

    # Team inventory
    team_carbon: int = 0
    team_oxygen: int = 0
    team_germanium: int = 0
    team_silicon: int = 0
    team_heart: int = 0
    team_influence: int = 0

    @property
    def cargo_total(self) -> int:
        return self.carbon + self.oxygen + self.germanium + self.silicon

    @property
    def cargo_capacity(self) -> int:
        # Use 40 for miners (deposit more frequently = faster team economy)
        return 40 if self.miner_gear else 4


@dataclass
class SlankyContext:
    """Passed to all goals, bundles everything needed for decision-making."""

    state: StateSnapshot
    role: str
    map: EntityMap
    blackboard: dict[str, Any]
    navigator: Navigator
    trace: Optional[TraceLog]
    action_names: list[str]
    agent_id: int
    step: int
    my_team_id: Optional[int] = None
    team_alignment: str | None = None
    shared: dict[str, Any] | None = None

    @property
    def my_alignment(self) -> str:
        """Alignment string for our team. Derived from team_id."""
        if self.team_alignment in {"cogs", "clips"}:
            return self.team_alignment
        return "cogs"

    @property
    def enemy_alignment(self) -> str:
        """Alignment string for enemy team. Derived from team_id."""
        if self.team_alignment in {"cogs", "clips"}:
            return "clips" if self.team_alignment == "cogs" else "cogs"
        return "clips"

    def team_property_filter(self) -> dict[str, str | int] | None:
        """Preferred filter for entities owned by this team."""
        if self.team_alignment in {"cogs", "clips"}:
            return {"alignment": self.team_alignment}
        return None

from __future__ import annotations

from cog_cyborg.memory import MemoryStore
from mettagrid_sdk.sdk import (
    GridPosition,
    KnownWorldState,
    MettagridState,
    SelfState,
    SemanticEntity,
    SemanticEvent,
    TeamSummary,
)

_DEFAULT_SHARED_INVENTORY = {
    "carbon": 10,
    "oxygen": 10,
    "germanium": 10,
    "silicon": 10,
}


def build_state(
    *,
    step: int,
    role: str,
    heart: int = 0,
    position: tuple[int, int] = (0, 0),
    visible_entities: list[SemanticEntity] | None = None,
    frontier_regions: list[str] | None = None,
    recent_events: list[SemanticEvent] | None = None,
    extra_inventory: dict[str, int] | None = None,
    team_id: str | None = "cogs",
    shared_inventory: dict[str, int] | None = None,
) -> MettagridState:
    inventory = {"energy": 90, role: 1, "heart": heart}
    if extra_inventory is not None:
        inventory.update(extra_inventory)
    resolved_shared_inventory = {}
    if shared_inventory is not None:
        resolved_shared_inventory = dict(_DEFAULT_SHARED_INVENTORY)
        resolved_shared_inventory.update(shared_inventory)
    return MettagridState(
        game="cogsguard",
        step=step,
        self_state=SelfState(
            entity_id="agent-0",
            entity_type="agent",
            position=GridPosition(x=position[0], y=position[1]),
            role=role,
            inventory=inventory,
            labels=["friendly"],
            status=[] if heart == 0 else ["has_heart"],
            attributes={"team": "cogs", "global_x": position[0], "global_y": position[1]},
        ),
        visible_entities=[] if visible_entities is None else visible_entities,
        known_world=KnownWorldState(frontier_regions=[] if frontier_regions is None else frontier_regions),
        team_summary=(
            None if team_id is None else TeamSummary(team_id=team_id, shared_inventory=resolved_shared_inventory)
        ),
        recent_events=[] if recent_events is None else recent_events,
    )


def build_semantic_state(
    *,
    step: int,
    role: str,
    heart: int = 0,
    position: tuple[int, int] = (0, 0),
    visible_entities: list[SemanticEntity] | None = None,
    frontier_regions: list[str] | None = None,
    recent_events: list[SemanticEvent] | None = None,
    extra_inventory: dict[str, int] | None = None,
    team_id: str | None = "cogs",
    shared_inventory: dict[str, int] | None = None,
) -> MettagridState:
    resolved_extra_inventory = {"hp": 100}
    if extra_inventory is not None:
        resolved_extra_inventory.update(extra_inventory)
    return build_state(
        step=step,
        role=role,
        heart=heart,
        position=position,
        visible_entities=visible_entities,
        frontier_regions=frontier_regions,
        recent_events=recent_events,
        extra_inventory=resolved_extra_inventory,
        team_id=team_id,
        shared_inventory={} if shared_inventory is None else shared_inventory,
    )


def build_aligner_state(
    *,
    step: int,
    heart: int,
    recent_events: list[SemanticEvent] | None = None,
) -> MettagridState:
    return build_state(
        step=step,
        role="aligner",
        heart=heart,
        visible_entities=[friendly_hub(), neutral_junction()],
        frontier_regions=["east_lane", "west_lane"],
        recent_events=recent_events,
    )


def friendly_hub() -> SemanticEntity:
    return SemanticEntity(
        entity_id="hub@0,1",
        entity_type="hub",
        position=GridPosition(x=0, y=1),
        labels=["hub", "friendly"],
        attributes={"owner": "cogs", "team": "cogs", "global_x": 0, "global_y": 1},
    )


def neutral_junction(
    *,
    labels: list[str] | None = None,
    x: int = 1,
    y: int = 0,
    entity_id: str | None = None,
) -> SemanticEntity:
    return SemanticEntity(
        entity_id=entity_id or f"junction@{x},{y}",
        entity_type="junction",
        position=GridPosition(x=x, y=y),
        labels=["junction", "neutral"] if labels is None else labels,
        attributes={"owner": "neutral", "global_x": x, "global_y": y},
    )


def enemy_junction() -> SemanticEntity:
    return SemanticEntity(
        entity_id="junction@2,0",
        entity_type="junction",
        position=GridPosition(x=2, y=0),
        labels=["junction", "enemy"],
        attributes={"owner": "clips", "global_x": 2, "global_y": 0},
    )


def neutralized_junction() -> SemanticEntity:
    return neutral_junction(x=2, y=0)


def extractor() -> SemanticEntity:
    return SemanticEntity(
        entity_id="oxygen_extractor@2,1",
        entity_type="oxygen_extractor",
        position=GridPosition(x=2, y=1),
        labels=["extractor", "friendly"],
        attributes={"team": "cogs", "global_x": 2, "global_y": 1},
    )


def friendly_agent(
    *,
    entity_id: str,
    x: int,
    y: int,
    role: str,
    resources: dict[str, int],
) -> SemanticEntity:
    attributes = {
        "team": "cogs",
        "role": role,
        "agent_id": int(entity_id.removeprefix("agent-")),
        "global_x": x,
        "global_y": y,
    }
    attributes.update(resources)
    return SemanticEntity(
        entity_id=entity_id,
        entity_type="agent",
        position=GridPosition(x=x, y=y),
        labels=["agent", "friendly"],
        attributes=attributes,
    )


def enemy_agent(
    *,
    entity_id: str = "agent-9",
    x: int = 2,
    y: int = 0,
    role: str = "scrambler",
) -> SemanticEntity:
    return SemanticEntity(
        entity_id=entity_id,
        entity_type="agent",
        position=GridPosition(x=x, y=y),
        labels=["agent", "enemy"],
        attributes={"team": "clips", "role": role, "global_x": x, "global_y": y},
    )


def event(
    event_type: str,
    step: int,
    summary: str,
    *,
    importance: float = 0.8,
    x: int = 0,
    y: int = 0,
) -> SemanticEvent:
    return SemanticEvent(
        event_id=f"{event_type}:{step}",
        event_type=event_type,
        step=step,
        location=GridPosition(x=x, y=y),
        importance=importance,
        summary=summary,
    )


def append_event(
    store: MemoryStore,
    *,
    record_id: str,
    event_type: str,
    summary: str,
    step: int,
    tags: list[str],
    importance: float,
    role_context: str = "aligner",
) -> None:
    store.append_event(
        record_id=record_id,
        event_type=event_type,
        summary=summary,
        game="cogsguard",
        step=step,
        role_context=role_context,
        tags=tags,
        importance=importance,
        location=GridPosition(x=1, y=0),
    )

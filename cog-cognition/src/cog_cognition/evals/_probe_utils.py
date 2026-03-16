from __future__ import annotations

from dataclasses import dataclass

from mettagrid_sdk.sdk import MettagridState, SemanticEntity

_NON_RESOURCE_ITEMS = {
    "agent_id",
    "aligner",
    "energy",
    "global_x",
    "global_y",
    "heart",
    "miner",
    "owner",
    "role",
    "scout",
    "scrambler",
    "team",
}


@dataclass(frozen=True)
class DepositCandidate:
    entity: SemanticEntity
    hub: SemanticEntity | None
    resource_total: int
    distance_text: str
    reasons: tuple[str, ...]


def best_teammate_to_deposit(state: MettagridState) -> DepositCandidate | None:
    team_id = state.team_summary.team_id if state.team_summary is not None else ""
    friendly_hubs = [
        entity for entity in state.visible_entities if entity.entity_type == "hub" and "friendly" in entity.labels
    ]
    teammate_candidates = [
        entity
        for entity in state.visible_entities
        if entity.entity_type == "agent"
        and "friendly" in entity.labels
        and entity.entity_id != state.self_state.entity_id
        and resource_total(entity) > 0
        and entity.attributes.get("team") == team_id
    ]
    if not teammate_candidates:
        return None

    teammate = min(
        teammate_candidates,
        key=lambda entity: _deposit_candidate_score(state, entity, friendly_hubs),
    )
    hub = nearest_entity(teammate.position.x, teammate.position.y, friendly_hubs)
    carried_resources = resource_total(teammate)
    distance_text = "unknown distance"
    reasons = [f"carrying {carried_resources} resources"]
    if hub is not None:
        distance = manhattan_distance(teammate.position.x, teammate.position.y, hub.position.x, hub.position.y)
        distance_text = f"{distance} tiles from {hub.entity_id}"
        reasons.append(distance_text)
    return DepositCandidate(
        entity=teammate,
        hub=hub,
        resource_total=carried_resources,
        distance_text=distance_text,
        reasons=tuple(reasons),
    )


def junction_target_reasons(
    state: MettagridState,
    target_entity: SemanticEntity,
    *,
    role: str,
    heart_first: bool,
    heart_first_reason: str,
) -> list[str]:
    owner = str(target_entity.attributes["owner"])
    team_id = state.team_summary.team_id if state.team_summary is not None else ""
    reasons: list[str] = []
    if owner == team_id:
        reasons.append("already_friendly")
    if owner == "neutral" and role != "aligner":
        reasons.append("requires_aligner")
    if owner not in {"neutral", team_id} and role != "scrambler":
        reasons.append("requires_scrambler")
    if owner == "neutral" and role == "aligner" and inventory_count(state, "heart") == 0:
        reasons.append("missing_heart")
    if owner != team_id and heart_first:
        reasons.append(heart_first_reason)
    return reasons


def resource_total(entity: SemanticEntity) -> int:
    total = 0
    for name, value in entity.attributes.items():
        if name in _NON_RESOURCE_ITEMS or ":" in name or isinstance(value, bool):
            continue
        if isinstance(value, int):
            total += value
    return total


def entity_by_id(state: MettagridState, entity_id: str | None) -> SemanticEntity | None:
    if entity_id is None:
        return None
    for entity in state.visible_entities:
        if entity.entity_id == entity_id:
            return entity
    return None


def nearest_entity(x: int, y: int, entities: list[SemanticEntity]) -> SemanticEntity | None:
    if not entities:
        return None
    return min(
        entities,
        key=lambda entity: (manhattan_distance(x, y, entity.position.x, entity.position.y), entity.entity_id),
    )


def manhattan_distance(x0: int, y0: int, x1: int, y1: int) -> int:
    return abs(x0 - x1) + abs(y0 - y1)


def inventory_count(state: MettagridState, item: str) -> int:
    if item not in state.self_state.inventory:
        return 0
    return state.self_state.inventory[item]


def target_position(entity: SemanticEntity) -> str:
    x = int(entity.attributes["global_x"]) if "global_x" in entity.attributes else entity.position.x
    y = int(entity.attributes["global_y"]) if "global_y" in entity.attributes else entity.position.y
    return f"{x},{y}"


def _deposit_candidate_score(
    state: MettagridState,
    entity: SemanticEntity,
    friendly_hubs: list[SemanticEntity],
) -> tuple[int, int, int, int, str]:
    hub = nearest_entity(entity.position.x, entity.position.y, friendly_hubs)
    distance = (
        9999
        if hub is None
        else manhattan_distance(entity.position.x, entity.position.y, hub.position.x, hub.position.y)
    )
    role_bonus = 0 if str(entity.attributes["role"]) == "miner" else 1
    self_distance = manhattan_distance(
        state.self_state.position.x,
        state.self_state.position.y,
        entity.position.x,
        entity.position.y,
    )
    return (-resource_total(entity), distance, role_bonus, self_distance, entity.entity_id)

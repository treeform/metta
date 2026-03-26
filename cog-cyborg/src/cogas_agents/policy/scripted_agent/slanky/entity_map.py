"""Sparse entity map for Slanky policy."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from cogas_agents.policy.scripted_agent.common.geometry import (
    is_within_observation_shape,
)


@dataclass
class Entity:
    """An object on the map."""

    type: str  # e.g. "carbon_extractor", "miner", "wall", "agent"
    properties: dict  # alignment, remaining_uses, inventory_amount, cooldown, etc.
    last_seen: int = 0


class EntityMap:
    """Sparse map of entities. Only stores non-empty cells.

    Maintains a type index for O(1) lookups by entity type.
    """

    def __init__(self) -> None:
        self.entities: dict[tuple[int, int], Entity] = {}
        self.explored: set[tuple[int, int]] = set()
        # Type index: maps entity type → set of positions
        self._type_index: dict[str, set[tuple[int, int]]] = {}
        # Precomputed observation mask offsets (cached on first call)
        self._obs_offsets: list[tuple[int, int]] | None = None

    def update_from_observation(
        self,
        agent_pos: tuple[int, int],
        obs_half_height: int,
        obs_half_width: int,
        visible_entities: dict[tuple[int, int], Entity],
        step: int,
    ) -> None:
        """Update map from current observation window.

        All cells in the observation window are marked as explored.
        Entities in the window are overwritten with fresh data.
        Entities no longer visible in the window are removed.
        """
        # Precompute observation mask offsets once (constant per game)
        if self._obs_offsets is None:
            offsets = []
            for dr in range(-obs_half_height, obs_half_height + 1):
                for dc in range(-obs_half_width, obs_half_width + 1):
                    if is_within_observation_shape(
                        row_offset=dr,
                        col_offset=dc,
                        row_radius=obs_half_height,
                        col_radius=obs_half_width,
                    ):
                        offsets.append((dr, dc))
            self._obs_offsets = offsets

        # Apply precomputed offsets to get observed positions
        ar, ac = agent_pos
        observed_positions: set[tuple[int, int]] = set()
        for dr, dc in self._obs_offsets:
            pos = (ar + dr, ac + dc)
            observed_positions.add(pos)
        self.explored.update(observed_positions)

        # Remove entities in observation mask that are no longer visible
        # Iterate observed positions (typically ~2800) instead of all entities (~5000+)
        to_remove = []
        for pos in observed_positions:
            if pos in self.entities and pos not in visible_entities:
                to_remove.append(pos)
        for pos in to_remove:
            self._remove_from_index(pos)
            del self.entities[pos]

        # Expire old synthetic walls — only check wall-type entities via index
        wall_positions = self._type_index.get("wall")
        if wall_positions:
            to_expire = []
            for pos in wall_positions:
                entity = self.entities.get(pos)
                if (
                    entity is not None
                    and entity.properties.get("synthetic")
                    and step - entity.last_seen > 500
                ):
                    to_expire.append(pos)
            for pos in to_expire:
                wall_positions.discard(pos)
                del self.entities[pos]

        # Add/update visible entities
        for pos, entity in visible_entities.items():
            entity.last_seen = step
            # Update type index: remove old entry if type changed
            old = self.entities.get(pos)
            if old is not None and old.type != entity.type:
                self._remove_from_index(pos)
            self.entities[pos] = entity
            self._type_index.setdefault(entity.type, set()).add(pos)

    def _remove_from_index(self, pos: tuple[int, int]) -> None:
        """Remove a position from the type index."""
        entity = self.entities.get(pos)
        if entity is not None:
            idx = self._type_index.get(entity.type)
            if idx is not None:
                idx.discard(pos)

    def find(
        self,
        type: Optional[str] = None,
        type_contains: Optional[str] = None,
        property_filter: Optional[dict] = None,
    ) -> list[tuple[tuple[int, int], Entity]]:
        """Query entities by type and/or properties.

        Uses type index for O(1) exact type lookups. Falls back to
        scanning for substring matches (type_contains).

        Args:
            type: Exact type match
            type_contains: Substring match on type
            property_filter: Dict of property key-value pairs that must match
        """
        # Fast path: exact type match using index
        if type is not None:
            positions = self._type_index.get(type)
            if not positions:
                return []
            if property_filter is None:
                return [
                    (pos, self.entities[pos])
                    for pos in positions
                    if pos in self.entities
                ]
            results = []
            for pos in positions:
                entity = self.entities.get(pos)
                if entity is None:
                    continue
                if all(
                    entity.properties.get(k) == v for k, v in property_filter.items()
                ):
                    results.append((pos, entity))
            return results

        # Substring match: scan matching type keys in index
        if type_contains is not None:
            candidates: set[tuple[int, int]] = set()
            for t, positions in self._type_index.items():
                if type_contains in t:
                    candidates.update(positions)
            if not candidates:
                return []
            if property_filter is None:
                return [
                    (pos, self.entities[pos])
                    for pos in candidates
                    if pos in self.entities
                ]
            results = []
            for pos in candidates:
                entity = self.entities.get(pos)
                if entity is None:
                    continue
                if all(
                    entity.properties.get(k) == v for k, v in property_filter.items()
                ):
                    results.append((pos, entity))
            return results

        # No type filter: scan all
        results = []
        for pos, entity in self.entities.items():
            if property_filter is not None:
                if not all(
                    entity.properties.get(k) == v for k, v in property_filter.items()
                ):
                    continue
            results.append((pos, entity))
        return results

    def find_nearest(
        self,
        from_pos: tuple[int, int],
        type: Optional[str] = None,
        type_contains: Optional[str] = None,
        property_filter: Optional[dict] = None,
        max_dist: Optional[int] = None,
    ) -> Optional[tuple[tuple[int, int], Entity]]:
        """Find nearest entity matching criteria."""
        matches = self.find(
            type=type, type_contains=type_contains, property_filter=property_filter
        )
        if not matches:
            return None

        best = None
        best_dist = float("inf")
        for pos, entity in matches:
            dist = abs(pos[0] - from_pos[0]) + abs(pos[1] - from_pos[1])
            if max_dist is not None and dist > max_dist:
                continue
            if dist < best_dist:
                best = (pos, entity)
                best_dist = dist
        return best

    def is_passable(self, pos: tuple[int, int]) -> bool:
        """Check if a position is passable (explored and not a wall/obstacle)."""
        if pos not in self.explored:
            return False
        entity = self.entities.get(pos)
        if entity is None:
            return True  # Explored empty cell
        # Agents are temporary obstacles, everything else is permanent
        if entity.type == "agent":
            return False
        # Walls are obstacles
        if entity.type == "wall":
            return False
        # Structures are obstacles (stations, extractors, junctions, etc.)
        # But we don't block pathfinding through them — goals that need adjacency
        # handle that via reach_adjacent=True
        return True  # Structures are passable for pathfinding

    def is_wall(self, pos: tuple[int, int]) -> bool:
        """Check if position is a wall."""
        entity = self.entities.get(pos)
        return entity is not None and entity.type == "wall"

    def is_structure(self, pos: tuple[int, int]) -> bool:
        """Check if position has a structure (non-wall, non-agent entity)."""
        entity = self.entities.get(pos)
        if entity is None:
            return False
        return entity.type not in ("wall", "agent")

    def is_free(self, pos: tuple[int, int]) -> bool:
        """Check if position is explored and has no entity."""
        return pos in self.explored and pos not in self.entities

    def has_agent(self, pos: tuple[int, int]) -> bool:
        """Check if position has an agent."""
        entity = self.entities.get(pos)
        return entity is not None and entity.type == "agent"

    def mark_failed_move(self, pos: tuple[int, int]) -> None:
        """Mark a position as impassable due to failed move attempts.

        Used when an agent repeatedly fails to move to a position, indicating
        it's blocked by an obstacle not detected in the observation (e.g.,
        asteroid boundary walls, invisible barriers).

        Creates a synthetic 'wall' entity at the position if one doesn't exist.
        """
        if pos not in self.entities:
            self.entities[pos] = Entity(type="wall", properties={"synthetic": True})
            self._type_index.setdefault("wall", set()).add(pos)
            self.explored.add(pos)

    def clear_far_entities(self, center: tuple[int, int], radius: int) -> None:
        """Remove entities and explored cells far from center after respawn."""
        to_remove = [
            pos
            for pos in self.entities
            if abs(pos[0] - center[0]) + abs(pos[1] - center[1]) > radius
        ]
        for pos in to_remove:
            self._remove_from_index(pos)
            del self.entities[pos]
        self.explored = {
            pos
            for pos in self.explored
            if abs(pos[0] - center[0]) + abs(pos[1] - center[1]) <= radius
        }

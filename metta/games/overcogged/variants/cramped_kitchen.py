"""Cramped kitchen variant: smaller map with tighter corridors."""

from __future__ import annotations

import random

from cogames.core import CoGameMissionVariant
from metta.games.overcogged.map import overcogged_map
from mettagrid.config.mettagrid_config import MettaGridConfig


class CrampedKitchenVariant(CoGameMissionVariant):
    """Override map builder to produce a smaller, more cramped kitchen."""

    name: str = "cramped_kitchen"
    description: str = "Smaller kitchen with tighter corridors and more counters."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        num_agents = env.game.num_agents

        # Build a cramped map: force small dimensions by using a low agent count
        # for sizing, then manually shrink and add more counters.
        cramped = overcogged_map(max(num_agents, 2), seed=42)

        # Shrink the map by trimming to a small core.
        # Target: 8x8 interior (10x10 total with walls).
        target_h = min(10, len(cramped.map_data))
        target_w = min(10, len(cramped.map_data[0]) if cramped.map_data else 10)

        # Crop map to target size, keeping top-left corner.
        new_map: list[list[str]] = []
        for r in range(target_h):
            row = cramped.map_data[r][:target_w]
            # Ensure border is walls.
            if r == 0 or r == target_h - 1:
                row = ["#"] * target_w
            else:
                row[0] = "#"
                if len(row) < target_w:
                    row.extend(["#"] * (target_w - len(row)))
                row[target_w - 1] = "#"
            new_map.append(row)

        # Fill more interior cells with counters (~60% of empty interior).
        empty_cells: list[tuple[int, int]] = []
        for r in range(1, target_h - 1):
            for c in range(1, target_w - 1):
                if new_map[r][c] == ".":
                    empty_cells.append((r, c))

        # Keep enough open for agents, fill rest with counters.
        rng = random.Random(42)
        rng.shuffle(empty_cells)
        # Reserve spots for agents, fill ~60% of remaining with counters.
        reserved = num_agents
        fillable = empty_cells[reserved:]
        num_counters = len(fillable) * 3 // 5
        for r, c in fillable[:num_counters]:
            new_map[r][c] = "C"

        # Ensure enough spawn points after cropping.
        spawns = sum(cell == "@" for row in new_map for cell in row)
        if spawns < num_agents:
            open_cells = [
                (r, c) for r in range(1, target_h - 1) for c in range(1, target_w - 1) if new_map[r][c] == "."
            ]
            rng.shuffle(open_cells)
            for r, c in open_cells[: num_agents - spawns]:
                new_map[r][c] = "@"

        cramped.map_data = new_map
        env.game.map_builder = cramped

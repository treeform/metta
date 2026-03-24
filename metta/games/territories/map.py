"""Map builder for territories: open field matching the original layout.

Original: 96x96 Perlin noise terrain with soil patches (crops grow there),
5 stone deposits at quarter positions + center, 8 agents in 4 pairs.
We approximate with an ASCII map: border walls, scattered crops on ~30%
of tiles (simulating soil), 5 stone deposits at fixed positions.
"""

from __future__ import annotations

import random

from mettagrid.map_builder.ascii import AsciiMapBuilder

# Original map is 96x96. With border walls we need 98x98 grid.
MAP_INNER = 96
MAP_SIZE = MAP_INNER + 2  # +2 for border walls
CROP_DENSITY = 0.10  # ~10% of tiles are soil/crop


def territories_map(num_agents: int = 8, seed: int | None = None) -> AsciiMapBuilder.Config:
    """Build an open-field ASCII map matching the original territories layout."""
    rng = random.Random(seed)
    size = MAP_SIZE
    inner = MAP_INNER

    # Start with empty grid
    grid: list[list[str]] = []
    for r in range(size):
        row: list[str] = []
        for c in range(size):
            if r == 0 or r == size - 1 or c == 0 or c == size - 1:
                row.append("#")
            else:
                row.append(".")
        grid.append(row)

    # Scatter crops on ~30% of inner tiles (simulating soil patches)
    inner_cells = [(r, c) for r in range(1, size - 1) for c in range(1, size - 1)]
    rng.shuffle(inner_cells)
    num_crops = int(len(inner_cells) * CROP_DENSITY)
    for r, c in inner_cells[:num_crops]:
        grid[r][c] = "C"

    # Place 5 stone deposits at original positions (quarters + center)
    stone_positions = [
        (int(0.25 * inner) + 1, int(0.25 * inner) + 1),
        (int(0.25 * inner) + 1, int(0.75 * inner) + 1),
        (int(0.75 * inner) + 1, int(0.25 * inner) + 1),
        (int(0.75 * inner) + 1, int(0.75 * inner) + 1),
        (int(0.50 * inner) + 1, int(0.50 * inner) + 1),
    ]
    for r, c in stone_positions:
        grid[r][c] = "S"

    # Place agents in 4 pairs near center (matching original spawn pattern).
    center_r = size // 2
    center_c = size // 2
    spawn_radius = 8
    center_cells = [
        (r, c)
        for r in range(center_r - spawn_radius, center_r + spawn_radius)
        for c in range(center_c - spawn_radius, center_c + spawn_radius)
        if 0 < r < size - 1 and 0 < c < size - 1 and grid[r][c] == "."
    ]
    rng.shuffle(center_cells)
    for i in range(min(num_agents, len(center_cells))):
        r, c = center_cells[i]
        grid[r][c] = "@"

    return AsciiMapBuilder.Config(
        map_data=grid,
        char_to_map_name={
            "#": "wall",
            ".": "empty",
            "C": "crop",
            "S": "mine",
            "@": "agent.agent",
        },
    )

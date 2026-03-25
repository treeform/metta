"""Kitchen map definitions for Overcogged.

Provides a hand-crafted Level 1 map (inspired by Overcooked 1-1) as the
default, and a procedural generator for larger agent counts.
"""

from __future__ import annotations

import random

from mettagrid.map_builder.ascii import AsciiMapBuilder

# Char mapping for the ASCII map builder.
CHAR_TO_MAP_NAME = {
    "#": "wall",
    ".": "empty",
    "P": "hub",
    "M": "miner_station",
    "D": "scrambler_station",
    "S": "junction",
    "I": "carbon_extractor",
    "C": "chest",
    "@": "agent.agent",
}

# ---------------------------------------------------------------------------
# Level 1 — inspired by Overcooked 1-1
# ---------------------------------------------------------------------------
# Layout (11 x 11):
#   - Junction (S) serving window at top center
#   - Hubs (P) cooking stations on the sides
#   - Carbon extractors (I) ingredient sources at bottom
#   - Miner station (M) and scrambler station (D) accessible inside
#   - Two chest rows creating parallel corridors
#   - Agents spawn in the central corridor
#
#  ###########
#  #..M.S.D..#
#  #.........#
#  #..CCCCC..#
#  #P..@.@..P#
#  #P.......P#
#  #..CCCCC..#
#  #.........#
#  #.I.I.I.I.#
#  ###########
#
LEVEL_1: list[list[str]] = [
    list("###########"),
    list("#..M.S.D..#"),
    list("#.........#"),
    list("#..CCCCC..#"),
    list("#P..@.@..P#"),
    list("#P.......P#"),
    list("#..CCCCC..#"),
    list("#.........#"),
    list("#.I.I.I.I.#"),
    list("###########"),
]


def _level_1_map(num_agents: int) -> AsciiMapBuilder.Config:
    """Return the fixed Level 1 map, placing extra agents on open tiles."""
    grid = [row[:] for row in LEVEL_1]

    # Count existing agent spawns.
    existing = sum(cell == "@" for row in grid for cell in row)

    if num_agents > existing:
        open_tiles = [(r, c) for r in range(1, len(grid) - 1) for c in range(1, len(grid[0]) - 1) if grid[r][c] == "."]
        rng = random.Random(42)
        rng.shuffle(open_tiles)
        for i in range(min(num_agents - existing, len(open_tiles))):
            r, c = open_tiles[i]
            grid[r][c] = "@"
    elif num_agents < existing:
        # Remove excess agents.
        removed = 0
        for r in range(len(grid)):
            for c in range(len(grid[0])):
                if grid[r][c] == "@":
                    if removed >= num_agents:
                        grid[r][c] = "."
                    removed += 1

    return AsciiMapBuilder.Config(
        map_data=grid,
        char_to_map_name=CHAR_TO_MAP_NAME,
    )


# ---------------------------------------------------------------------------
# Procedural generator (for large agent counts)
# ---------------------------------------------------------------------------


def _procedural_map(num_agents: int, seed: int | None = None) -> AsciiMapBuilder.Config:
    """Build a procedural kitchen ASCII map for many agents."""
    rng = random.Random(seed)

    base = max(10, 6 + num_agents * 2)
    inner_w = min(base, 20)
    inner_h = min(base, 16)
    width = inner_w + 2
    height = inner_h + 2

    grid: list[list[str]] = []
    for r in range(height):
        row: list[str] = []
        for c in range(width):
            if r == 0 or r == height - 1 or c == 0 or c == width - 1:
                row.append("#")
            else:
                row.append(".")
        grid.append(row)

    wall_adjacent: list[tuple[int, int]] = []
    for r in range(1, height - 1):
        for c in range(1, width - 1):
            if r == 1 or r == height - 2 or c == 1 or c == width - 2:
                wall_adjacent.append((r, c))

    rng.shuffle(wall_adjacent)

    stations: list[tuple[str, int]] = [
        ("P", 2),
        ("M", 1),
        ("D", 1),
        ("S", 1),
        ("I", 2),
    ]

    placed = 0
    for char, count in stations:
        for _ in range(count):
            if placed < len(wall_adjacent):
                r, c = wall_adjacent[placed]
                grid[r][c] = char
                placed += 1

    mid_start = 3
    mid_end = height - 3
    chest_positions: list[tuple[int, int]] = []
    for r in range(mid_start, mid_end + 1, 2):
        for c in range(3, width - 3):
            if grid[r][c] == ".":
                chest_positions.append((r, c))

    rng.shuffle(chest_positions)
    num_chests = max(2, len(chest_positions) * 2 // 5)
    for r, c in chest_positions[:num_chests]:
        grid[r][c] = "C"

    open_tiles = [(r, c) for r in range(1, height - 1) for c in range(1, width - 1) if grid[r][c] == "."]
    rng.shuffle(open_tiles)
    for i in range(min(num_agents, len(open_tiles))):
        r, c = open_tiles[i]
        grid[r][c] = "@"

    return AsciiMapBuilder.Config(
        map_data=grid,
        char_to_map_name=CHAR_TO_MAP_NAME,
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# Max agents that fit comfortably on the Level 1 map.
_LEVEL_1_MAX_AGENTS = 4


def overcogged_map(num_agents: int, seed: int | None = None) -> AsciiMapBuilder.Config:
    """Return a kitchen map appropriate for the given agent count.

    Uses the hand-crafted Level 1 layout for small teams (up to 4 agents),
    and falls back to the procedural generator for larger groups.
    """
    if num_agents <= _LEVEL_1_MAX_AGENTS:
        return _level_1_map(num_agents)
    return _procedural_map(num_agents, seed=seed)

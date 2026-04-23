"""Maze generation using recursive backtracking with iterative DFS."""

import random
from collections import deque
from dataclasses import dataclass

# Bitmask representation for walls
NORTH = 0b0001
SOUTH = 0b0010
EAST = 0b0100
WEST = 0b1000

# Direction mappings
OPPOSITE = {
    NORTH: SOUTH,
    SOUTH: NORTH,
    EAST: WEST,
    WEST: EAST,
}

DIRECTION_DELTA = {
    NORTH: (-1, 0),
    SOUTH: (1, 0),
    EAST: (0, 1),
    WEST: (0, -1),
}

DIRECTION_NAMES = [NORTH, SOUTH, EAST, WEST]

NAME_FROM_DIR = {
    NORTH: "NORTH",
    SOUTH: "SOUTH",
    EAST: "EAST",
    WEST: "WEST",
}


@dataclass
class Maze:
    """Represents a maze with walls encoded as bitmasks."""

    rows: int
    cols: int
    grid: list[list[int]]
    start: tuple[int, int]
    exit: tuple[int, int]

    def in_bounds(self, r: int, c: int) -> bool:
        """Check if cell coordinates are within maze bounds."""
        return 0 <= r < self.rows and 0 <= c < self.cols

    def has_passage(self, r: int, c: int, direction: int) -> bool:
        """Check if there's a passage from cell (r, c) in the given direction."""
        if not self.in_bounds(r, c):
            return False
        return (self.grid[r][c] & direction) == 0

    def neighbors(self, cell: tuple[int, int]) -> list[tuple[int, int]]:
        """Get list of reachable neighbor cells from given cell."""
        r, c = cell
        result = []

        for direction in DIRECTION_NAMES:
            if self.has_passage(r, c, direction):
                dr, dc = DIRECTION_DELTA[direction]
                nr, nc = r + dr, c + dc
                if self.in_bounds(nr, nc):
                    result.append((nr, nc))

        return result

    def shortest_path(self, start: tuple[int, int], end: tuple[int, int]) -> list[tuple[int, int]] | None:
        """Find shortest path from start to end using BFS."""
        if not self.in_bounds(*start) or not self.in_bounds(*end):
            return None

        queue = deque([(start, [start])])
        visited = {start}

        while queue:
            cell, path = queue.popleft()

            if cell == end:
                return path

            for neighbor in self.neighbors(cell):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))

        return None

    def remove_wall(self, r1: int, c1: int, r2: int, c2: int) -> None:
        """Remove wall between two adjacent cells."""
        if not self.in_bounds(r1, c1) or not self.in_bounds(r2, c2):
            return

        # Determine direction from cell1 to cell2
        dr, dc = r2 - r1, c2 - c1

        direction = None
        if dr == -1 and dc == 0:
            direction = NORTH
        elif dr == 1 and dc == 0:
            direction = SOUTH
        elif dr == 0 and dc == 1:
            direction = EAST
        elif dr == 0 and dc == -1:
            direction = WEST
        else:
            return  # Not adjacent

        # Remove wall from both sides
        self.grid[r1][c1] &= ~direction
        self.grid[r2][c2] &= ~OPPOSITE[direction]


@dataclass
class GatedMaze:
    """Represents a maze with gates placed along the path."""

    maze: Maze
    gates: list[tuple[int, int]]  # gate positions in path order
    gate_types: list[str]  # "riddle", "riddle", "combo"
    regions: dict[int, set[tuple[int, int]]]  # region_id -> set of cells

    def gate_at(self, r: int, c: int) -> int | None:
        """Return gate index if cell contains a gate, None otherwise."""
        pos = (r, c)
        if pos in self.gates:
            return self.gates.index(pos)
        return None


def generate_maze(rows: int, cols: int, seed: int) -> Maze:
    """
    Generate a maze using recursive backtracking with iterative DFS.

    Args:
        rows: Number of rows in the maze
        cols: Number of columns in the maze
        seed: Random seed for deterministic generation

    Returns:
        A Maze instance with all cells connected
    """
    rng = random.Random(seed)

    # Initialize grid with all walls present (all bits set)
    grid = [[NORTH | SOUTH | EAST | WEST for _ in range(cols)] for _ in range(rows)]

    # Choose random start in top-left 5x5 region
    start_r = rng.randint(0, min(4, rows - 1))
    start_c = rng.randint(0, min(4, cols - 1))
    start = (start_r, start_c)

    # Choose random exit in bottom-right 5x5 region
    exit_r = rng.randint(max(0, rows - 5), rows - 1)
    exit_c = rng.randint(max(0, cols - 5), cols - 1)
    exit = (exit_r, exit_c)

    # Create maze object
    maze = Maze(rows=rows, cols=cols, grid=grid, start=start, exit=exit)

    # Iterative DFS using explicit stack to avoid recursion limits
    visited = set()
    stack = [start]

    while stack:
        current = stack[-1]
        r, c = current

        if current not in visited:
            visited.add(current)

        # Get unvisited neighbors
        unvisited_neighbors = []
        for direction in DIRECTION_NAMES:
            dr, dc = DIRECTION_DELTA[direction]
            nr, nc = r + dr, c + dc

            if maze.in_bounds(nr, nc) and (nr, nc) not in visited:
                unvisited_neighbors.append(((nr, nc), direction))

        if unvisited_neighbors:
            # Choose random unvisited neighbor
            (nr, nc), direction = rng.choice(unvisited_neighbors)

            # Remove wall between current and neighbor
            maze.remove_wall(r, c, nr, nc)

            # Push neighbor onto stack
            stack.append((nr, nc))
        else:
            # Backtrack
            stack.pop()

    return maze


def _partition_regions(maze: Maze, gates: list[tuple[int, int]]) -> dict[int, set[tuple[int, int]]]:
    """
    Partition the maze into regions separated by gates.

    Gates divide the maze into 4 regions:
    - Region 0: from start to gate 0
    - Region 1: from gate 0 to gate 1
    - Region 2: from gate 1 to gate 2
    - Region 3: from gate 2 to exit

    Args:
        maze: The maze to partition
        gates: List of gate positions in path order

    Returns:
        Dictionary mapping region_id to set of cells in that region
    """
    regions: dict[int, set[tuple[int, int]]] = {}
    gate_set = set(gates)
    assigned = set()

    # Region boundaries:
    # Region 0: start from maze.start, stop at gates[0]
    # Region 1: start from gates[0], stop at gates[1]
    # Region 2: start from gates[1], stop at gates[2]
    # Region 3: start from gates[2], stop at nothing (reach exit)

    boundaries = [maze.start] + list(gates)

    for region_id in range(4):
        start_cell = boundaries[region_id]

        # Build list of gates to stop at (all gates except the starting one)
        stop_gates = gate_set - {start_cell}

        region_cells = set()
        queue = deque([start_cell])
        visited_this_region = {start_cell}

        while queue:
            cell = queue.popleft()

            # Skip if already assigned to another region
            if cell in assigned and cell != start_cell:
                continue

            # Add cell to this region
            region_cells.add(cell)
            assigned.add(cell)

            # Explore neighbors
            for neighbor in maze.neighbors(cell):
                if neighbor in visited_this_region:
                    continue
                if neighbor in assigned:
                    continue

                visited_this_region.add(neighbor)

                # Don't cross into other gates
                if neighbor in stop_gates:
                    continue

                queue.append(neighbor)

        regions[region_id] = region_cells

    return regions


def _remove_extra_walls(maze: Maze, regions: dict[int, set[tuple[int, int]]], rng: random.Random) -> None:
    """
    Remove extra walls within each region to create loops.

    Args:
        maze: The maze to modify
        regions: Dictionary of region_id to cells
        rng: Random number generator for deterministic wall removal
    """
    for region_cells in regions.values():
        # Find all candidate walls within this region
        candidates = []

        for r, c in region_cells:
            # Check each direction
            for direction in DIRECTION_NAMES:
                dr, dc = DIRECTION_DELTA[direction]
                nr, nc = r + dr, c + dc

                # Check if wall exists and both cells are in same region
                if (nr, nc) in region_cells and not maze.has_passage(r, c, direction):
                    # Store as sorted tuple to avoid duplicates
                    wall = tuple(sorted([(r, c), (nr, nc)]))
                    candidates.append(wall)

        # Deduplicate candidates
        unique_candidates = list(set(candidates))

        # Remove ~5-8% of walls
        removal_fraction = rng.uniform(0.05, 0.08)
        num_to_remove = int(len(unique_candidates) * removal_fraction)

        # Randomly select walls to remove
        walls_to_remove = rng.sample(unique_candidates, min(num_to_remove, len(unique_candidates)))

        for wall in walls_to_remove:
            (r1, c1), (r2, c2) = wall
            maze.remove_wall(r1, c1, r2, c2)


def generate_maze_with_gates(rows: int, cols: int, seed: int) -> GatedMaze:
    """
    Generate a maze with gates placed along the shortest path.

    Args:
        rows: Number of rows in the maze
        cols: Number of columns in the maze
        seed: Random seed for deterministic generation

    Returns:
        A GatedMaze instance with gates and regions
    """
    rng = random.Random(seed)

    # Generate base tree maze
    maze = generate_maze(rows, cols, seed)

    # Find shortest path from start to exit
    path = maze.shortest_path(maze.start, maze.exit)
    if not path:
        raise ValueError("No path found from start to exit")

    # Place gates at ~33%, ~66%, ~90% along the path
    # Ensure gates are not at start or exit
    path_length = len(path)
    gate_positions = [
        int(path_length * 0.33),
        int(path_length * 0.66),
        int(path_length * 0.90),
    ]

    # Ensure gates are within valid range (not at start or end)
    gates = []
    for pos in gate_positions:
        pos = max(1, min(pos, path_length - 2))
        gates.append(path[pos])

    gate_types = ["bucket", "riddle", "combo"]

    # Partition into regions
    regions = _partition_regions(maze, gates)

    # Remove extra walls within regions
    _remove_extra_walls(maze, regions, rng)

    return GatedMaze(maze=maze, gates=gates, gate_types=gate_types, regions=regions)

from app.maze import generate_maze, generate_maze_with_gates


def test_maze_dimensions():
    maze = generate_maze(rows=50, cols=50, seed=42)
    assert maze.rows == 50
    assert maze.cols == 50


def test_maze_connectivity():
    """Every cell should be reachable from start."""
    maze = generate_maze(rows=10, cols=10, seed=42)
    visited = set()
    stack = [maze.start]
    while stack:
        cell = stack.pop()
        if cell in visited:
            continue
        visited.add(cell)
        for neighbor in maze.neighbors(cell):
            if neighbor not in visited:
                stack.append(neighbor)
    assert len(visited) == 10 * 10


def test_maze_start_in_top_left():
    maze = generate_maze(rows=50, cols=50, seed=42)
    r, c = maze.start
    assert r < 5 and c < 5


def test_maze_exit_in_bottom_right():
    maze = generate_maze(rows=50, cols=50, seed=42)
    r, c = maze.exit
    assert r >= 45 and c >= 45


def test_maze_has_path_from_start_to_exit():
    maze = generate_maze(rows=20, cols=20, seed=42)
    path = maze.shortest_path(maze.start, maze.exit)
    assert path is not None
    assert path[0] == maze.start
    assert path[-1] == maze.exit


def test_maze_deterministic_with_seed():
    m1 = generate_maze(rows=20, cols=20, seed=123)
    m2 = generate_maze(rows=20, cols=20, seed=123)
    assert m1.grid == m2.grid


def test_gated_maze_has_three_gates():
    maze = generate_maze_with_gates(rows=50, cols=50, seed=42)
    assert len(maze.gates) == 3


def test_gates_are_on_shortest_path():
    maze = generate_maze_with_gates(rows=50, cols=50, seed=42)
    path = maze.maze.shortest_path(maze.maze.start, maze.maze.exit)
    for gate_pos in maze.gates:
        assert gate_pos in path


def test_gates_ordered_along_path():
    maze = generate_maze_with_gates(rows=50, cols=50, seed=42)
    path = maze.maze.shortest_path(maze.maze.start, maze.maze.exit)
    indices = [path.index(g) for g in maze.gates]
    assert indices == sorted(indices)


def test_regions_are_separated_by_gates():
    """Removing gates should partition the maze into 4 disconnected regions."""
    gated = generate_maze_with_gates(rows=20, cols=20, seed=42)
    assert len(gated.regions) == 4
    all_cells = set()
    for region_cells in gated.regions.values():
        assert not all_cells & region_cells
        all_cells |= region_cells
    assert len(all_cells) == 20 * 20


def test_extra_walls_removed_within_regions():
    """After wall removal, there should be more passages than a pure tree maze."""
    tree_maze = generate_maze(rows=20, cols=20, seed=42)
    gated = generate_maze_with_gates(rows=20, cols=20, seed=42)

    # Count cleared wall bits (0 bits = passages)
    def count_passages(grid):
        total = 0
        for row in grid:
            for cell in row:
                # Count bits that are 0 (passages open)
                for bit in [1, 2, 4, 8]:
                    if not (cell & bit):
                        total += 1
        return total

    tree_passages = count_passages(tree_maze.grid)
    gated_passages = count_passages(gated.maze.grid)
    assert gated_passages > tree_passages

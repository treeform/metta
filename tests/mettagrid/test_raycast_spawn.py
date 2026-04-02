"""Tests for RaycastSpawnMutation — spawns objects along cardinal rays."""

from mettagrid.config.action_config import ActionsConfig, MoveActionConfig, NoopActionConfig
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter import isA, isNot, query, targetHas
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    GameConfig,
    GridObjectConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.mutation.raycast_spawn_mutation import RaycastSpawnMutation
from mettagrid.config.render_config import RenderConfig
from mettagrid.config.tag import typeTag
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator.simulator import Simulation

RESOURCES = ["hp", "fuse", "life"]


def _bomb() -> GridObjectConfig:
    return GridObjectConfig(
        name="bomb",
        inventory=InventoryConfig(
            limits={"timer": ResourceLimitsConfig(base=10, max=10, resources=["fuse"])},
            initial={"fuse": 0},
        ),
    )


def _explosion() -> GridObjectConfig:
    return GridObjectConfig(
        name="explosion",
        inventory=InventoryConfig(
            limits={"life": ResourceLimitsConfig(base=1, max=1, resources=["life"])},
            initial={"life": 1},
        ),
    )


def _cfg(num_agents: int, map_data: list[list[str]], events: dict[str, EventConfig]) -> MettaGridConfig:
    return MettaGridConfig(
        game=GameConfig(
            num_agents=num_agents,
            max_steps=100,
            resource_names=RESOURCES,
            actions=ActionsConfig(move=MoveActionConfig(), noop=NoopActionConfig()),
            agents=[
                AgentConfig(
                    inventory=InventoryConfig(
                        limits={"health": ResourceLimitsConfig(base=1, max=1, resources=["hp"])},
                        initial={"hp": 1},
                    ),
                )
                for _ in range(num_agents)
            ],
            objects={"wall": WallConfig(), "bomb": _bomb(), "explosion": _explosion()},
            events=events,
            render=RenderConfig(),
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name={
                    "#": "wall",
                    ".": "empty",
                    "@": "agent.agent",
                    "B": "bomb",
                },
            ),
        ),
    )


def _step_all(sim: Simulation) -> None:
    for i in range(sim.num_agents):
        sim.agent(i).set_action("noop")
    sim.step()


def _spawn_event(max_range=2, blocker=None):
    """Event that spawns explosions along rays from exploding bombs."""
    return EventConfig(
        name="spawn_blast",
        target_query=query(typeTag("bomb")),
        timesteps=periodic(start=0, period=1),
        filters=[isNot(targetHas({"fuse": 1}))],
        mutations=[
            RaycastSpawnMutation(
                object_type="explosion",
                directions=["north", "south", "east", "west"],
                max_range=max_range,
                blocker=blocker or [],
            ),
        ],
        max_targets=None,
    )


def _find_explosions(sim: Simulation) -> list[tuple[int, int]]:
    return sorted((obj["r"], obj["c"]) for obj in sim.grid_objects().values() if obj.get("type_name") == "explosion")


class TestRaycastSpawnCrossPattern:
    def test_spawns_cross_pattern(self):
        """Spawns explosion objects in 4 cardinal directions from bomb."""
        # Bomb at (3,3), open space around it. Agent tucked in corner.
        map_data = [
            ["#", "#", "#", "#", "#", "#", "#"],
            ["#", "@", ".", ".", ".", ".", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", ".", ".", "B", ".", ".", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"spawn": _spawn_event(max_range=2)}), seed=42)
        _step_all(sim)
        explosions = _find_explosions(sim)
        # Should be cross: N1, N2, S1, S2, E1, E2, W1, W2
        expected = sorted(
            [
                (1, 3),
                (2, 3),  # north 1, 2
                (4, 3),
                (5, 3),  # south 1, 2
                (3, 1),
                (3, 2),  # west 1, 2
                (3, 4),
                (3, 5),  # east 1, 2
            ]
        )
        assert explosions == expected

    def test_no_diagonal_spawns(self):
        """No explosions at diagonal cells."""
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", "@", ".", ".", "#"],
            ["#", ".", "B", ".", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"spawn": _spawn_event(max_range=1)}), seed=42)
        _step_all(sim)
        explosions = _find_explosions(sim)
        # Only 4 cardinal neighbors, no diagonals
        expected = sorted([(1, 2), (3, 2), (2, 1), (2, 3)])
        assert explosions == expected


class TestRaycastSpawnBlocker:
    def test_wall_stops_ray(self):
        """Wall blocks the ray — no explosions past it."""
        # Bomb at (1,1), wall at (1,3).
        map_data = [
            ["#", "#", "#", "#", "#", "#"],
            ["#", "B", ".", "#", ".", "#"],
            ["#", "@", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#", "#"],
        ]
        sim = Simulation(
            _cfg(1, map_data, {"spawn": _spawn_event(max_range=3, blocker=[isA("wall")])}),
            seed=42,
        )
        _step_all(sim)
        explosions = _find_explosions(sim)
        # East ray: (1,2) spawned, (1,3) is wall — stops. (1,4) NOT spawned.
        assert (1, 2) in explosions
        assert (1, 4) not in explosions

    def test_does_not_spawn_on_occupied_cells(self):
        """No explosion spawned where an object already exists."""
        # Bomb at (1,1), wall at (1,2). Wall cell is occupied — no spawn there.
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", "B", "#", ".", "#"],
            ["#", ".", ".", "@", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(
            _cfg(1, map_data, {"spawn": _spawn_event(max_range=2, blocker=[isA("wall")])}),
            seed=42,
        )
        _step_all(sim)
        explosions = _find_explosions(sim)
        # Only south (2,1) should have an explosion
        assert (2, 1) in explosions
        assert (1, 2) not in explosions  # wall is there, not an explosion


class TestRaycastSpawnMaxRange:
    def test_respects_max_range(self):
        """Explosions don't spawn beyond max_range."""
        map_data = [
            ["#", "#", "#", "#", "#", "#", "#"],
            ["#", "@", ".", ".", ".", ".", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", ".", ".", "B", ".", ".", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"spawn": _spawn_event(max_range=1)}), seed=42)
        _step_all(sim)
        explosions = _find_explosions(sim)
        # Only range 1: 4 cells
        assert len(explosions) == 4
        # Range 2 cells should NOT have explosions
        assert (1, 3) not in explosions
        assert (5, 3) not in explosions

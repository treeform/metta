"""Tests for RaycastQuery — cardinal ray-casting with blocker occlusion.

Validates that RaycastQuery correctly:
- Hits targets along cardinal rays from source objects
- Stops at blockers (first object matching blocker filters)
- Does NOT hit diagonal cells
- Respects max_range
- Handles include_blocker flag
"""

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
from mettagrid.config.mutation import updateTarget
from mettagrid.config.raycast_query import raycastQuery
from mettagrid.config.render_config import RenderConfig
from mettagrid.config.tag import typeTag
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator.simulator import Simulation

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

RESOURCES = ["hp", "fuse", "crate_hp"]


def _bomb() -> GridObjectConfig:
    return GridObjectConfig(
        name="bomb",
        inventory=InventoryConfig(
            limits={"timer": ResourceLimitsConfig(base=10, max=10, resources=["fuse"])},
            initial={"fuse": 0},  # Already exploding (fuse=0)
        ),
    )


def _crate() -> GridObjectConfig:
    return GridObjectConfig(
        name="crate",
        inventory=InventoryConfig(
            limits={"health": ResourceLimitsConfig(base=1, max=1, resources=["crate_hp"])},
            initial={"crate_hp": 1},
        ),
    )


def _exploding_bomb_query():
    return query(typeTag("bomb"), [isNot(targetHas({"fuse": 1}))])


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
            objects={"wall": WallConfig(), "bomb": _bomb(), "crate": _crate()},
            events=events,
            render=RenderConfig(),
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name={
                    "#": "wall",
                    ".": "empty",
                    "@": "agent.agent",
                    "B": "bomb",
                    "C": "crate",
                },
            ),
        ),
    )


def _step_all(sim: Simulation, n: int = 1) -> None:
    for _ in range(n):
        for i in range(sim.num_agents):
            sim.agent(i).set_action("noop")
        sim.step()


def _blast_query_event(blocker=None, include_blocker=True, max_range=2):
    """Create a blast event using RaycastQuery as target_query."""
    return EventConfig(
        name="blast",
        target_query=raycastQuery(
            source=_exploding_bomb_query(),
            max_range=max_range,
            blocker=blocker or [],
            include_blocker=include_blocker,
        ),
        timesteps=periodic(start=0, period=1),
        filters=[targetHas({"hp": 1})],
        mutations=[updateTarget({"hp": -1})],
        max_targets=None,
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestRaycastQueryCardinalHit:
    def test_hits_adjacent_cardinal(self):
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", "B", "@", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"blast": _blast_query_event()}), seed=42)
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 0

    def test_hits_range_2_cardinal(self):
        map_data = [
            ["#", "#", "#", "#", "#", "#"],
            ["#", ".", "B", ".", "@", "#"],
            ["#", ".", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"blast": _blast_query_event()}), seed=42)
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 0

    def test_hits_all_four_directions(self):
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", "@", ".", "#"],
            ["#", "@", "B", "@", "#"],
            ["#", ".", "@", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(4, map_data, {"blast": _blast_query_event()}), seed=42)
        _step_all(sim)
        for i in range(4):
            assert sim.agent(i).inventory.get("hp", 0) == 0, f"Agent {i} should be hit"


class TestRaycastQueryDiagonal:
    def test_diagonal_not_hit(self):
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", ".", "@", "#"],
            ["#", ".", "B", ".", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"blast": _blast_query_event()}), seed=42)
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 1


class TestRaycastQueryBlocker:
    def test_wall_blocks_ray(self):
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", "B", "#", "@", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(
            _cfg(1, map_data, {"blast": _blast_query_event(blocker=[isA("wall")], max_range=3)}),
            seed=42,
        )
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 1

    def test_crate_blocks_ray(self):
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", "B", "C", "@", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(
            _cfg(1, map_data, {"blast": _blast_query_event(blocker=[isA("crate")], max_range=3)}),
            seed=42,
        )
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 1

    def test_unblocked_direction_still_hits(self):
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "B", "#", ".", "#"],
            ["#", "@", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(
            _cfg(1, map_data, {"blast": _blast_query_event(blocker=[isA("wall")], max_range=2)}),
            seed=42,
        )
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 0


class TestRaycastQueryMaxRange:
    def test_out_of_range(self):
        map_data = [
            ["#", "#", "#", "#", "#", "#", "#"],
            ["#", ".", "B", ".", ".", "@", "#"],
            ["#", ".", ".", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(1, map_data, {"blast": _blast_query_event(max_range=2)}), seed=42)
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 1


class TestRaycastQueryIncludeBlocker:
    def test_blocker_hit_when_included(self):
        """Crate on the ray is found by query when include_blocker=True."""
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", "B", "C", "@", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        event = EventConfig(
            name="blast_crates",
            target_query=raycastQuery(
                source=_exploding_bomb_query(),
                max_range=2,
                blocker=[isA("crate")],
                include_blocker=True,
            ),
            timesteps=periodic(start=0, period=1),
            filters=[targetHas({"crate_hp": 1})],
            mutations=[updateTarget({"crate_hp": -1})],
            max_targets=None,
        )
        sim = Simulation(_cfg(1, map_data, {"blast": event}), seed=42)
        rn = sim.resource_names
        _step_all(sim)
        crates = [obj for obj in sim.grid_objects().values() if obj.get("type_name") == "crate"]
        assert len(crates) == 1
        inv = {rn[k]: v for k, v in crates[0].get("inventory", {}).items() if v > 0}
        assert inv.get("crate_hp", 0) == 0

    def test_blocker_not_hit_when_excluded(self):
        """Crate on the ray is NOT found by query when include_blocker=False."""
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", "B", "C", "@", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        event = EventConfig(
            name="blast_crates",
            target_query=raycastQuery(
                source=_exploding_bomb_query(),
                max_range=2,
                blocker=[isA("crate")],
                include_blocker=False,
            ),
            timesteps=periodic(start=0, period=1),
            filters=[targetHas({"crate_hp": 1})],
            mutations=[updateTarget({"crate_hp": -1})],
            max_targets=None,
        )
        sim = Simulation(_cfg(1, map_data, {"blast": event}), seed=42)
        rn = sim.resource_names
        _step_all(sim)
        crates = [obj for obj in sim.grid_objects().values() if obj.get("type_name") == "crate"]
        assert len(crates) == 1
        inv = {rn[k]: v for k, v in crates[0].get("inventory", {}).items() if v > 0}
        assert inv.get("crate_hp", 0) == 1


class TestRaycastQueryDirections:
    """The directions parameter controls which arms are walked."""

    def test_east_only_hits_east(self):
        """With directions=["east"], only east arm is walked."""
        # Bomb at (2,2). Agents at (1,2) north and (2,3) east.
        # Only east agent should be hit.
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", "@", ".", "#"],  # agent 0 (north of bomb)
            ["#", ".", "B", "@", "#"],  # agent 1 (east of bomb)
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
        event = EventConfig(
            name="blast",
            target_query=raycastQuery(
                source=_exploding_bomb_query(),
                max_range=2,
                directions=["east"],
                blocker=[],
            ),
            timesteps=periodic(start=0, period=1),
            filters=[targetHas({"hp": 1})],
            mutations=[updateTarget({"hp": -1})],
            max_targets=None,
        )
        sim = Simulation(_cfg(2, map_data, {"blast": event}), seed=42)
        _step_all(sim)
        assert sim.agent(0).inventory.get("hp", 0) == 1, "North agent should NOT be hit"
        assert sim.agent(1).inventory.get("hp", 0) == 0, "East agent should be hit"

    def test_default_directions_hits_all_four(self):
        """Default (no directions specified) hits all 4 cardinal arms."""
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", "@", ".", "#"],  # north
            ["#", "@", "B", "@", "#"],  # west and east
            ["#", ".", "@", ".", "#"],  # south
            ["#", "#", "#", "#", "#"],
        ]
        sim = Simulation(_cfg(4, map_data, {"blast": _blast_query_event()}), seed=42)
        _step_all(sim)
        for i in range(4):
            assert sim.agent(i).inventory.get("hp", 0) == 0, f"Agent {i} should be hit"

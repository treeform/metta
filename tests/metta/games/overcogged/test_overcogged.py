"""Comprehensive test suite for the Overcogged game.

Tests each variant individually using minimal environments with deterministic layouts,
then integration tests with the full variant and game registry.
"""

from metta.games.games import make_game
from metta.games.overcogged.game import (
    CARRY_RESOURCES,
    COOK_TIME,
    GEAR_RESOURCES,
    INGREDIENTS_NEEDED,
    RESOURCE_NAMES,
    _carbon_extractor,
    _chest,
    _game_events,
    _hub,
    _junction,
    _miner_station,
    _scrambler_station,
)
from metta.games.overcogged.variants.burn import BURN_TIME, BurnVariant
from metta.games.overcogged.variants.fast_burn import FAST_BURN_TIME, FastBurnVariant
from metta.games.overcogged.variants.long_cook import LONG_COOK_TIME, LongCookVariant
from metta.games.overcogged.variants.recipes import EXTRA_CARRY, RecipesVariant
from metta.games.overcogged.variants.short_cook import SHORT_COOK_TIME, ShortCookVariant
from metta.games.overcogged.variants.tips import TipsVariant
from mettagrid.config.action_config import ActionsConfig, MoveActionConfig, NoopActionConfig
from mettagrid.config.game_value import stat as game_stat
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.render_config import RenderConfig
from mettagrid.config.reward_config import reward
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator.simulator import Simulation

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _game_cfg(
    num_agents: int = 1,
    max_steps: int = 200,
    map_data: list[list[str]] | None = None,
    char_to_map_name: dict[str, str] | None = None,
) -> MettaGridConfig:
    """Build a full overcogged config with all base objects/events."""
    if map_data is None:
        map_data = [
            ["#", "#", "#", "#", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "@", ".", ".", "#"],
            ["#", ".", ".", ".", "#"],
            ["#", "#", "#", "#", "#"],
        ]
    if char_to_map_name is None:
        char_to_map_name = {"#": "wall", "@": "agent.agent", ".": "empty"}

    objects = {
        "wall": WallConfig(),
        "carbon_extractor": _carbon_extractor(),
        "hub": _hub(),
        "miner_station": _miner_station(),
        "scrambler_station": _scrambler_station(),
        "chest": _chest(),
        "junction": _junction(),
    }

    events = _game_events()

    return MettaGridConfig(
        game=GameConfig(
            num_agents=num_agents,
            max_steps=max_steps,
            resource_names=list(RESOURCE_NAMES),
            actions=ActionsConfig(noop=NoopActionConfig(), move=MoveActionConfig()),
            agents=[
                AgentConfig(
                    inventory=InventoryConfig(
                        limits={
                            "carry": ResourceLimitsConfig(base=1, max=1, resources=list(CARRY_RESOURCES)),
                            "gear": ResourceLimitsConfig(base=1, max=1, resources=list(GEAR_RESOURCES)),
                            "item_count": ResourceLimitsConfig(base=1, max=1, resources=["num_items"]),
                        },
                        initial={"miner": 1},
                    ),
                    rewards={
                        "deliveries": reward(game_stat("delivery", delta=True), weight=1.0),
                    },
                )
                for _ in range(num_agents)
            ],
            objects=objects,
            events=events,
            render=RenderConfig(object_status={"agent": {}}),
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name=char_to_map_name,
            ),
        ),
    )


def _sim(cfg: MettaGridConfig, seed: int = 42) -> Simulation:
    return Simulation(cfg, seed=seed)


def _step_noop(sim: Simulation, n: int = 1) -> None:
    for _ in range(n):
        for i in range(sim.num_agents):
            sim.agent(i).set_action("noop")
        sim.step()


def _find_object_by_type(sim: Simulation, type_name: str) -> dict | None:
    objects = sim.grid_objects()
    for obj in objects.values():
        if obj.get("type_name") == type_name:
            return obj
    return None


def _object_inventory(sim: Simulation, type_name: str) -> dict[str, int]:
    obj = _find_object_by_type(sim, type_name)
    assert obj is not None, f"No object of type {type_name} found"
    raw = obj.get("inventory", {})
    resource_names = sim.resource_names
    return {resource_names[k]: v for k, v in raw.items() if v > 0}


# ---------------------------------------------------------------------------
# TestBaseGame
# ---------------------------------------------------------------------------


class TestBaseGame:
    def test_game_creates_via_registry(self):
        env = make_game("overcogged", num_agents=2)
        assert isinstance(env, MettaGridConfig)

    def test_resources_present(self):
        env = make_game("overcogged", num_agents=2)
        for r in RESOURCE_NAMES:
            assert r in env.game.resource_names

    def test_objects_present(self):
        env = make_game("overcogged", num_agents=2)
        for obj in ["wall", "carbon_extractor", "hub", "miner_station", "scrambler_station", "chest", "junction"]:
            assert obj in env.game.objects

    def test_events_present(self):
        env = make_game("overcogged", num_agents=2)
        assert "cook_tick" in env.game.events
        assert "cook_complete" in env.game.events

    def test_agent_starts_with_miner(self):
        env = make_game("overcogged", num_agents=2)
        agent_cfg = env.game.agents[0]
        assert agent_cfg.inventory.initial.get("miner") == 1

    def test_agent_gear_slot(self):
        env = make_game("overcogged", num_agents=2)
        agent_cfg = env.game.agents[0]
        gear = agent_cfg.inventory.limits["gear"]
        assert gear.max == 1
        assert "miner" in gear.resources
        assert "scrambler" in gear.resources


# ---------------------------------------------------------------------------
# TestCarbonExtractor
# ---------------------------------------------------------------------------


class TestCarbonExtractor:
    def test_pick_up_with_miner(self):
        """Agent with miner gear picks up carbon."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "I", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "I": "carbon_extractor"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        # Agent starts with miner gear.
        assert agent.inventory.get("miner", 0) == 1

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 1
        sim.close()

    def test_cannot_pick_up_with_scrambler(self):
        """Agent with scrambler gear cannot pick up carbon."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "I", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "I": "carbon_extractor"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"scrambler": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 0
        sim.close()

    def test_cannot_pick_up_when_carrying(self):
        """Agent already carrying an item cannot pick up carbon."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "I", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "I": "carbon_extractor"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"miner": 1, "heart": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 0
        assert agent.inventory.get("heart", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestGearStations
# ---------------------------------------------------------------------------


class TestGearStations:
    def test_miner_station_gives_miner(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "M", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "M": "miner_station"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"scrambler": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("miner", 0) == 1
        assert agent.inventory.get("scrambler", 0) == 0
        sim.close()

    def test_scrambler_station_gives_scrambler(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "D", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "D": "scrambler_station"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        # Agent starts with miner.
        assert agent.inventory.get("miner", 0) == 1

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("scrambler", 0) == 1
        assert agent.inventory.get("miner", 0) == 0
        sim.close()

    def test_cannot_swap_to_same_gear(self):
        """Miner station does nothing if agent already has miner."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "M", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "M": "miner_station"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        # Agent already has miner.
        assert agent.inventory.get("miner", 0) == 1

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("miner", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestHub
# ---------------------------------------------------------------------------


class TestHub:
    def test_deposit_carbon(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"miner": 1, "carbon": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 0
        hub_inv = _object_inventory(sim, "hub")
        # Hub started with carbon=3, after 1 deposit it should be 2.
        assert hub_inv.get("carbon", 0) == INGREDIENTS_NEEDED - 1
        sim.close()

    def test_pickup_heart_with_scrambler(self):
        """Agent with scrambler gear picks up heart (scrambler NOT consumed)."""
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        # Deposit 3 carbon and cook.
        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, COOK_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1

        # Swap to scrambler and pick up heart.
        agent.set_inventory({"scrambler": 1})
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("heart", 0) == 1
        assert agent.inventory.get("scrambler", 0) == 1  # Scrambler NOT consumed
        sim.close()

    def test_cannot_pickup_heart_with_miner(self):
        """Agent with miner gear cannot pick up heart."""
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, COOK_TIME + 1)

        # Agent has miner gear, no scrambler — cannot pick up heart.
        agent.set_inventory({"miner": 1})
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("heart", 0) == 0
        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1
        sim.close()

    def test_cannot_deposit_when_hub_has_heart(self):
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()
        _step_noop(sim, COOK_TIME + 1)

        agent.set_inventory({"miner": 1, "carbon": 1})
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestCookingEvents
# ---------------------------------------------------------------------------


class TestCookingEvents:
    def test_cook_tick_decrements_energy(self):
        """After depositing 3 carbon (missing=0), energy ticks down."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, 5)
        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("energy", 0) < COOK_TIME
        sim.close()

    def test_cook_complete_produces_heart(self):
        """After COOK_TIME ticks, heart produced and hub resets."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, COOK_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1
        # Hub resets: carbon, missing back to INGREDIENTS_NEEDED, energy back to COOK_TIME.
        assert hub_inv.get("carbon", 0) == INGREDIENTS_NEEDED
        assert hub_inv.get("missing", 0) == INGREDIENTS_NEEDED
        assert hub_inv.get("energy", 0) == COOK_TIME
        sim.close()

    def test_no_cook_tick_without_3_carbon(self):
        """With only 2 carbon (missing=1), energy stays at COOK_TIME."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(2):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, 10)
        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("energy", 0) == COOK_TIME
        sim.close()


# ---------------------------------------------------------------------------
# TestChest
# ---------------------------------------------------------------------------


class TestChest:
    def test_deposit_item(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "C", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "C": "chest"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"miner": 1, "carbon": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 0
        chest_inv = _object_inventory(sim, "chest")
        assert chest_inv.get("carbon", 0) == 1
        sim.close()

    def test_withdraw_item(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "C", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "C": "chest"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        agent.set_inventory({"miner": 1, "carbon": 1})
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 0
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 1
        sim.close()

    def test_scrambler_cannot_deposit(self):
        """Agent with scrambler gear cannot deposit into chest."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "C", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "C": "chest"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"scrambler": 1, "carbon": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 1
        chest_inv = _object_inventory(sim, "chest")
        assert chest_inv.get("carbon", 0) == 0
        sim.close()

    def test_scrambler_cannot_withdraw(self):
        """Agent with scrambler gear cannot withdraw from chest."""
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "C", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "C": "chest"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        # First deposit with miner.
        agent.set_inventory({"miner": 1, "carbon": 1})
        agent.set_action("move_east")
        sim.step()
        assert agent.inventory.get("carbon", 0) == 0

        # Try withdraw with scrambler.
        agent.set_inventory({"scrambler": 1})
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("carbon", 0) == 0
        chest_inv = _object_inventory(sim, "chest")
        assert chest_inv.get("carbon", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestJunction
# ---------------------------------------------------------------------------


class TestJunction:
    def test_serve_heart(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "S", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "junction"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"scrambler": 1, "heart": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("heart", 0) == 0
        assert agent.inventory.get("scrambler", 0) == 1  # Scrambler NOT consumed
        sim.close()

    def test_cannot_serve_without_heart(self):
        cfg = _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "S", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "S": "junction"},
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"scrambler": 1})

        agent.set_action("move_east")
        sim.step()

        assert agent.inventory.get("scrambler", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestFullPipeline
# ---------------------------------------------------------------------------


class TestFullPipeline:
    def test_complete_cooking_cycle(self):
        """Full cycle: gather carbon -> cook -> swap gear -> pick up heart -> deliver."""
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "M", "D", "S", "#"],
                ["#", ".", ".", ".", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#", "#", "#", "#"],
            ],
            char_to_map_name={
                "#": "wall",
                "@": "agent.agent",
                ".": "empty",
                "P": "hub",
                "M": "miner_station",
                "D": "scrambler_station",
                "S": "junction",
            },
        )
        sim = _sim(cfg)
        agent = sim.agent(0)

        # Step 1: Deposit 3 carbon into hub (agent starts with miner).
        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        # Step 2: Wait for cooking.
        _step_noop(sim, COOK_TIME + 1)
        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1

        # Step 3: Swap to scrambler and pick up heart.
        # Navigation is tested by other tests; use set_inventory for gear swap.
        agent.set_inventory({"scrambler": 1})
        agent.set_action("move_east")  # Hit hub at (2,2)
        sim.step()
        assert agent.inventory.get("heart", 0) == 1
        assert agent.inventory.get("scrambler", 0) == 1

        # Step 4: Deliver at junction. Navigate around hub.
        agent.set_action("move_south")
        sim.step()
        for _ in range(5):
            agent.set_action("move_east")
            sim.step()
        initial_reward = agent.episode_reward
        agent.set_action("move_north")  # Hit junction at (2,6)
        sim.step()

        assert agent.inventory.get("heart", 0) == 0
        assert agent.episode_reward > initial_reward
        sim.close()


# ---------------------------------------------------------------------------
# TestRecipesVariant
# ---------------------------------------------------------------------------


class TestRecipesVariant:
    def _recipes_cfg(self):
        return _game_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )

    def test_extra_resources_added(self):
        cfg = self._recipes_cfg()
        RecipesVariant().modify_env(None, cfg)
        for r in EXTRA_CARRY:
            assert r in cfg.game.resource_names

    def test_extractor_objects_added(self):
        cfg = self._recipes_cfg()
        RecipesVariant().modify_env(None, cfg)
        assert "oxygen_extractor" in cfg.game.objects
        assert "germanium_extractor" in cfg.game.objects
        assert "silicon_extractor" in cfg.game.objects

    def test_per_hub_objects_created(self):
        cfg = self._recipes_cfg()
        RecipesVariant().modify_env(None, cfg)
        # Base "hub" is replaced with per-hub "hub_0".
        assert "hub" not in cfg.game.objects
        assert "hub_0" in cfg.game.objects
        # Per-hub object keeps name="hub" for typeTag matching.
        assert cfg.game.objects["hub_0"].name == "hub"

    def test_per_hub_recipe_events_added(self):
        cfg = self._recipes_cfg()
        RecipesVariant().modify_env(None, cfg)
        # Per-hub recipe events: recipe_hub0_stepN.
        recipe_events = [k for k in cfg.game.events if k.startswith("recipe_hub0_")]
        assert len(recipe_events) > 0


# ---------------------------------------------------------------------------
# TestBurnVariant
# ---------------------------------------------------------------------------


class TestBurnVariant:
    def test_burn_resources_added(self):
        cfg = _game_cfg()
        BurnVariant().modify_env(None, cfg)
        assert "laser" in cfg.game.resource_names
        assert "decoder" in cfg.game.resource_names

    def test_burn_events_added(self):
        cfg = _game_cfg()
        BurnVariant().modify_env(None, cfg)
        assert "burn_tick" in cfg.game.events
        assert "burn_complete" in cfg.game.events

    def test_dish_burns_after_burn_time(self):
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        BurnVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()
        _step_noop(sim, COOK_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1

        _step_noop(sim, BURN_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 0
        assert hub_inv.get("decoder", 0) == 1
        sim.close()

    def test_clear_burned(self):
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        BurnVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()
        _step_noop(sim, COOK_TIME + BURN_TIME + 5)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("decoder", 0) == 1

        # Empty-handed agent clears burned.
        agent.set_inventory({"miner": 1})
        agent.set_action("move_east")
        sim.step()

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("decoder", 0) == 0
        sim.close()


# ---------------------------------------------------------------------------
# TestTipsVariant
# ---------------------------------------------------------------------------


class TestTipsVariant:
    def test_tips_reward_added(self):
        cfg = _game_cfg()
        TipsVariant().modify_env(None, cfg)
        for agent_cfg in cfg.game.agents:
            assert "tips" in agent_cfg.rewards


# ---------------------------------------------------------------------------
# TestShortCookVariant
# ---------------------------------------------------------------------------


class TestShortCookVariant:
    def test_cook_completes_faster(self):
        cfg = _game_cfg(
            max_steps=200,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        ShortCookVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, SHORT_COOK_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestLongCookVariant
# ---------------------------------------------------------------------------


class TestLongCookVariant:
    def test_cook_takes_longer(self):
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        LongCookVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()

        _step_noop(sim, COOK_TIME + 1)
        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 0

        _step_noop(sim, LONG_COOK_TIME - COOK_TIME)
        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestFastBurnVariant
# ---------------------------------------------------------------------------


class TestFastBurnVariant:
    def test_burn_faster(self):
        cfg = _game_cfg(
            max_steps=500,
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "P", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "P": "hub"},
        )
        BurnVariant().modify_env(None, cfg)
        FastBurnVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)

        for _ in range(3):
            agent.set_inventory({"miner": 1, "carbon": 1})
            agent.set_action("move_east")
            sim.step()
        _step_noop(sim, COOK_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("heart", 0) == 1

        _step_noop(sim, FAST_BURN_TIME + 1)

        hub_inv = _object_inventory(sim, "hub")
        assert hub_inv.get("decoder", 0) == 1
        sim.close()


# ---------------------------------------------------------------------------
# TestCrampedKitchenVariant
# ---------------------------------------------------------------------------


class TestCrampedKitchenVariant:
    def test_map_is_smaller(self):
        env = make_game("overcogged", num_agents=2, variants=["cramped_kitchen"])
        map_data = env.game.map_builder.map_data
        assert len(map_data) <= 10
        assert len(map_data[0]) <= 10


# ---------------------------------------------------------------------------
# TestFullVariant
# ---------------------------------------------------------------------------


class TestFullVariant:
    def test_full_creates_env(self):
        env = make_game("overcogged", num_agents=2, variants=["full"])
        sim = Simulation(env, seed=42)
        _step_noop(sim, 10)
        sim.close()

    def test_full_has_all_resources(self):
        env = make_game("overcogged", num_agents=2, variants=["full"])
        resources = env.game.resource_names
        for r in RESOURCE_NAMES:
            assert r in resources
        for r in EXTRA_CARRY:
            assert r in resources
        assert "laser" in resources
        assert "decoder" in resources

"""Comprehensive test suite for the Territories game.

Tests each variant individually using minimal environments with deterministic layouts,
then integration tests with the full variant and game registry.
"""

from metta.games.games import make_game
from metta.games.territories.game import TerritoriesGame
from metta.games.territories.variants.auto_eat import (
    INITIAL_SATIATION,
    MAX_FOOD_CARRIED,
    AutoEatVariant,
)
from metta.games.territories.variants.barricade import WALL_HP_MAX, BarricadeVariant
from metta.games.territories.variants.building import BuildingVariant
from metta.games.territories.variants.combat import DEFENSE_FOOD_COST, CombatVariant
from metta.games.territories.variants.crops import INITIAL_CROP_FOOD, CropsVariant
from metta.games.territories.variants.food import FoodVariant
from metta.games.territories.variants.genes import N_GENES, GenesVariant
from metta.games.territories.variants.hp import MAX_HP, HpVariant
from metta.games.territories.variants.mating import MatingVariant
from metta.games.territories.variants.metabolism import METABOLISM_PERIOD, MetabolismVariant
from metta.games.territories.variants.seasons import (
    DROPS_PER_SEASON,
    SEASON_FOOD_PER_CROP,
    SeasonsVariant,
)
from metta.games.territories.variants.stone import STONE_PER_DEPOSIT, STONE_PER_MINE, StoneVariant
from metta.games.territories.variants.storage import MAX_CACHE_FOOD, StorageVariant
from mettagrid.config.action_config import (
    ActionsConfig,
    MoveActionConfig,
    NoopActionConfig,
)
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.render_config import RenderConfig
from mettagrid.map_builder.ascii import AsciiMapBuilder
from mettagrid.simulator import Simulation

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _base_cfg(
    num_agents: int = 1,
    max_steps: int = 100,
    resource_names: list[str] | None = None,
    actions: ActionsConfig | None = None,
    agents: list[AgentConfig] | None = None,
    objects: dict | None = None,
    map_data: list[list[str]] | None = None,
    char_to_map_name: dict[str, str] | None = None,
) -> MettaGridConfig:
    """Build a minimal MettaGridConfig suitable for variant testing."""
    if map_data is None:
        if num_agents == 1:
            map_data = [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", ".", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ]
        else:
            map_data = [
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "@", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ]
    if char_to_map_name is None:
        char_to_map_name = {"#": "wall", "@": "agent.agent", ".": "empty"}
    if agents is None:
        agents = [
            AgentConfig(
                inventory=InventoryConfig(
                    limits={"gear": ResourceLimitsConfig(base=1, max=1, resources=[])},
                ),
                rewards={},
            )
            for _ in range(num_agents)
        ]
    if actions is None:
        actions = ActionsConfig(noop=NoopActionConfig(), move=MoveActionConfig())
    return MettaGridConfig(
        game=GameConfig(
            num_agents=num_agents,
            max_steps=max_steps,
            resource_names=resource_names or [],
            actions=actions,
            agents=agents,
            objects=objects or {"wall": WallConfig()},
            render=RenderConfig(object_status={"agent": {}}),
            map_builder=AsciiMapBuilder.Config(
                map_data=map_data,
                char_to_map_name=char_to_map_name,
            ),
        ),
    )


def _apply_variants(cfg: MettaGridConfig, *variant_classes: type) -> MettaGridConfig:
    """Instantiate and apply variant classes in order."""
    for cls in variant_classes:
        cls().modify_env(None, cfg)
    return cfg


def _sim(cfg: MettaGridConfig, seed: int = 42) -> Simulation:
    return Simulation(cfg, seed=seed)


def _step_noop(sim: Simulation, n: int = 1) -> None:
    for _ in range(n):
        for i in range(sim.num_agents):
            sim.agent(i).set_action("noop")
        sim.step()


# ---------------------------------------------------------------------------
# 1. Food variant
# ---------------------------------------------------------------------------


class TestFoodVariant:
    """Food resource exists, fed_ticks reward accumulates when food >= 1."""

    def test_food_resource_added(self):
        cfg = _base_cfg()
        FoodVariant().modify_env(None, cfg)
        assert "food" in cfg.game.resource_names

    def test_agent_initial_food(self):
        cfg = _base_cfg()
        FoodVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)
        assert agent.inventory.get("food", 0) == 20
        sim.close()

    def test_food_reward_accumulates(self):
        max_steps = 100
        cfg = _base_cfg(max_steps=max_steps)
        FoodVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)
        weight = 1.0 / max_steps

        _step_noop(sim, 10)
        expected = 10 * weight
        assert abs(agent.episode_reward - expected) < 0.001

        sim.close()

    def test_food_reward_zero_without_food(self):
        cfg = _base_cfg(max_steps=100)
        FoodVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"food": 0})

        _step_noop(sim, 10)
        assert abs(agent.episode_reward) < 0.001
        sim.close()


# ---------------------------------------------------------------------------
# 2. Metabolism variant
# ---------------------------------------------------------------------------


class TestMetabolismVariant:
    """Food drains over time via metabolism event."""

    def test_metabolism_event_created(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant)
        assert "metabolism" in cfg.game.events

    def test_food_drains_over_time(self):
        cfg = _base_cfg(max_steps=200)
        _apply_variants(cfg, FoodVariant, MetabolismVariant)
        sim = _sim(cfg)
        agent = sim.agent(0)
        initial_food = agent.inventory["food"]

        _step_noop(sim, METABOLISM_PERIOD * 5)
        assert agent.inventory["food"] < initial_food
        sim.close()

    def test_food_does_not_go_below_zero(self):
        cfg = _base_cfg(max_steps=200)
        _apply_variants(cfg, FoodVariant, MetabolismVariant)
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"food": 2})

        _step_noop(sim, METABOLISM_PERIOD * 10)
        assert agent.inventory.get("food", 0) == 0
        sim.close()


# ---------------------------------------------------------------------------
# 3. Auto-eat variant
# ---------------------------------------------------------------------------


class TestAutoEatVariant:
    """Satiation resource exists, metabolism drains satiation not food."""

    def test_satiation_resource_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant)
        assert "satiation" in cfg.game.resource_names

    def test_food_limit_increased(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant)
        limit = cfg.game.agents[0].inventory.limits["food"].base
        assert limit == MAX_FOOD_CARRIED

    def test_satiation_drains_not_food(self):
        cfg = _base_cfg(max_steps=200)
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant)
        sim = _sim(cfg)
        agent = sim.agent(0)
        # Give agent lots of food and full satiation
        agent.set_inventory({"food": 50, "satiation": INITIAL_SATIATION})

        _step_noop(sim, METABOLISM_PERIOD * 5)
        # Satiation should have drained (metabolism drains satiation)
        # But auto-eat restores from food, so satiation may stay high
        # The key test: metabolism event targets satiation, not food directly
        # Verify the metabolism event targets satiation
        event = cfg.game.events["metabolism"]
        assert event.mutations[0].deltas.get("satiation") == -1
        assert "food" not in event.mutations[0].deltas
        sim.close()

    def test_auto_eat_transfers_food_to_satiation(self):
        cfg = _base_cfg(max_steps=200)
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant)
        sim = _sim(cfg)
        agent = sim.agent(0)
        # Set satiation below max and give food
        agent.set_inventory({"food": 50, "satiation": 50})

        _step_noop(sim, 10)
        # Auto-eat should have transferred some food to satiation
        food = agent.inventory["food"]
        # Food should decrease (transferred to satiation)
        assert food < 50
        sim.close()

    def test_initial_satiation_value(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant)
        sim = _sim(cfg)
        assert sim.agent(0).inventory["satiation"] == INITIAL_SATIATION
        sim.close()


# ---------------------------------------------------------------------------
# 4. Crops variant
# ---------------------------------------------------------------------------


class TestCropsVariant:
    """Crop objects exist and can be harvested for food."""

    def test_crop_object_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, CropsVariant)
        assert "crop" in cfg.game.objects

    def test_crop_has_initial_food(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, CropsVariant)
        crop_cfg = cfg.game.objects["crop"]
        assert crop_cfg.inventory.initial["food"] == INITIAL_CROP_FOOD

    def test_harvest_crop_gives_food(self):
        cfg = _base_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "C", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "C": "crop"},
        )
        _apply_variants(cfg, FoodVariant, CropsVariant)
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"food": 0})

        # Move east onto crop
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory["food"] >= INITIAL_CROP_FOOD
        sim.close()

    def test_crop_has_harvest_handlers(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, CropsVariant)
        crop_cfg = cfg.game.objects["crop"]
        assert any(h.name == "harvest" for h in crop_cfg.on_use_handler.handlers)


# ---------------------------------------------------------------------------
# 5. Stone variant
# ---------------------------------------------------------------------------


class TestStoneVariant:
    """Stone deposits exist, mining withdraws 1 stone, deposit has 600 stone."""

    def test_stone_resource_added(self):
        cfg = _base_cfg()
        StoneVariant().modify_env(None, cfg)
        assert "stone" in cfg.game.resource_names

    def test_stone_deposit_object_added(self):
        cfg = _base_cfg()
        StoneVariant().modify_env(None, cfg)
        assert "stone_deposit" in cfg.game.objects

    def test_deposit_initial_stone(self):
        cfg = _base_cfg()
        StoneVariant().modify_env(None, cfg)
        deposit_cfg = cfg.game.objects["stone_deposit"]
        assert deposit_cfg.inventory.initial["stone"] == STONE_PER_DEPOSIT

    def test_mine_withdraws_stone(self):
        cfg = _base_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "D", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "D": "mine"},
        )
        StoneVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)

        # Move east onto deposit
        agent.set_action("move_east")
        sim.step()

        assert agent.inventory["stone"] == STONE_PER_MINE
        sim.close()


# ---------------------------------------------------------------------------
# 6. Combat variant
# ---------------------------------------------------------------------------


class TestCombatVariant:
    """Attack config enabled with swords vibe, defense_resources set."""

    def test_attack_action_enabled(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant)
        assert cfg.game.actions.attack is not None
        assert cfg.game.actions.attack.enabled

    def test_attack_vibes_swords(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant)
        assert cfg.game.actions.attack.vibes == ["swords"]

    def test_defense_resources_set(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant)
        assert cfg.game.actions.attack.defense_resources == {"food": DEFENSE_FOOD_COST}

    def test_change_vibe_action_exists(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant)
        assert cfg.game.actions.change_vibe is not None
        vibe_names = {v.name for v in cfg.game.actions.change_vibe.vibes}
        assert "swords" in vibe_names
        assert "default" in vibe_names

    def test_weapon_and_armor_use_stone(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant)
        assert cfg.game.actions.attack.weapon_resources == {"stone": 1}
        assert cfg.game.actions.attack.armor_resources == {"stone": 1}


# ---------------------------------------------------------------------------
# 7. HP variant
# ---------------------------------------------------------------------------


class TestHpVariant:
    """HP resource exists (initial=3), attack defense uses hp."""

    def test_hp_resource_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, HpVariant)
        assert "hp" in cfg.game.resource_names

    def test_initial_hp(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant, StoneVariant, CombatVariant, HpVariant)
        sim = _sim(cfg)
        assert sim.agent(0).inventory["hp"] == MAX_HP
        sim.close()

    def test_defense_uses_hp(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, HpVariant)
        assert cfg.game.actions.attack.defense_resources == {"hp": 1}

    def test_loot_includes_all_resources(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, HpVariant)
        loot = cfg.game.actions.attack.success.loot
        assert "food" in loot
        assert "stone" in loot
        assert "satiation" in loot


# ---------------------------------------------------------------------------
# 8. Building variant
# ---------------------------------------------------------------------------


class TestBuildingVariant:
    """Build handler added to move chain with hammer vibe + SpawnObjectMutation."""

    def test_build_handler_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant)
        handler_names = [h.name for h in cfg.game.actions.move.handlers]
        assert "build_wall" in handler_names

    def test_hammer_vibe_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant)
        vibe_names = {v.name for v in cfg.game.actions.change_vibe.vibes}
        assert "hammer" in vibe_names
        assert "swords" in vibe_names
        assert "default" in vibe_names


# ---------------------------------------------------------------------------
# 9. Barricade variant
# ---------------------------------------------------------------------------


class TestBarricadeVariant:
    """Barricade object exists with hp=8, build targets barricade."""

    def test_barricade_object_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant, BarricadeVariant)
        assert "barricade" in cfg.game.objects

    def test_barricade_initial_hp(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant, BarricadeVariant)
        barricade = cfg.game.objects["barricade"]
        assert barricade.inventory.initial["wall_hp"] == WALL_HP_MAX

    def test_barricade_has_hit_handler(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant, BarricadeVariant)
        barricade = cfg.game.objects["barricade"]
        assert barricade.on_use_handler.name == "hit"

    def test_build_targets_barricade(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant, BarricadeVariant)
        # Barricade variant replaces the build_wall handler's SpawnObjectMutation target
        build_handler = next(h for h in cfg.game.actions.move.handlers if h.name == "build_wall")
        spawn_mutations = [m for m in build_handler.mutations if hasattr(m, "object_type")]
        assert any(m.object_type == "barricade" for m in spawn_mutations)

    def test_wall_hp_resource_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, BuildingVariant, BarricadeVariant)
        assert "wall_hp" in cfg.game.resource_names


# ---------------------------------------------------------------------------
# 10. Storage variant
# ---------------------------------------------------------------------------


class TestStorageVariant:
    """Cache objects exist with withdraw/deposit handlers."""

    def test_chest_object_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, StorageVariant)
        assert "cache" in cfg.game.objects

    def test_chest_has_withdraw_handler(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, StorageVariant)
        chest = cfg.game.objects["cache"]
        assert any(h.name == "withdraw" for h in chest.on_use_handler.handlers)

    def test_chest_has_deposit_handler(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, StorageVariant)
        chest = cfg.game.objects["cache"]
        assert any(h.name == "deposit" for h in chest.on_use_handler.handlers)

    def test_chest_max_capacity(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, StorageVariant)
        chest = cfg.game.objects["cache"]
        assert chest.inventory.default_limit == MAX_CACHE_FOOD

    def test_chest_deposit_requires_package_vibe(self):
        """Deposit requires package vibe; default vibe withdraws instead."""
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, StorageVariant)
        chest = cfg.game.objects["cache"]
        deposit_handler = next(h for h in chest.on_use_handler.handlers if h.name == "deposit")
        # First filter must be package vibe check
        assert deposit_handler.filters[0].filter_type == "vibe"
        assert deposit_handler.filters[0].vibe == "package"

    def test_chest_withdraw_interaction(self):
        """Starving agent withdraws from chest."""
        cfg = _base_cfg(
            map_data=[
                ["#", "#", "#", "#", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "@", "X", ".", "#"],
                ["#", ".", ".", ".", "#"],
                ["#", "#", "#", "#", "#"],
            ],
            char_to_map_name={"#": "wall", "@": "agent.agent", ".": "empty", "X": "cache"},
        )
        _apply_variants(cfg, FoodVariant, StoneVariant, CombatVariant, StorageVariant)
        # Set chest initial food
        cfg.game.objects["cache"] = cfg.game.objects["cache"].model_copy(
            update={"inventory": InventoryConfig(initial={"food": 50}, default_limit=MAX_CACHE_FOOD)}
        )
        sim = _sim(cfg)
        agent = sim.agent(0)
        agent.set_inventory({"food": 5})  # Below 10 threshold

        # Move east onto chest
        agent.set_action("move_east")
        sim.step()

        # Agent should have withdrawn food
        assert agent.inventory["food"] > 5
        sim.close()


# ---------------------------------------------------------------------------
# 11. Genes variant
# ---------------------------------------------------------------------------


class TestGenesVariant:
    """Gene resources exist with random binary values, gene tags assigned."""

    def test_gene_resources_added(self):
        cfg = _base_cfg()
        GenesVariant().modify_env(None, cfg)
        for g in range(N_GENES):
            assert f"gene_{g}" in cfg.game.resource_names

    def test_gene_values_binary(self):
        cfg = _base_cfg()
        GenesVariant().modify_env(None, cfg)
        sim = _sim(cfg)
        agent = sim.agent(0)
        for g in range(N_GENES):
            val = agent.inventory.get(f"gene_{g}", 0)
            assert val in (0, 1), f"gene_{g} should be 0 or 1, got {val}"
        sim.close()

    def test_gene_tags_assigned(self):
        cfg = _base_cfg()
        GenesVariant().modify_env(None, cfg)
        agent_cfg = cfg.game.agents[0]
        gene_tags = [t for t in agent_cfg.tags if t.startswith("gene_")]
        assert len(gene_tags) == N_GENES

    def test_gene_tags_declared_in_game(self):
        cfg = _base_cfg()
        GenesVariant().modify_env(None, cfg)
        for g in range(N_GENES):
            for allele in range(2):
                assert f"gene_{g}:{allele}" in cfg.game.tags

    def test_each_agent_gets_unique_team_id(self):
        cfg = _base_cfg(num_agents=2)
        GenesVariant().modify_env(None, cfg)
        assert cfg.game.agents[0].team_id != cfg.game.agents[1].team_id


# ---------------------------------------------------------------------------
# 12. Mating variant
# ---------------------------------------------------------------------------


class TestMatingVariant:
    """Kid resource exists, mate handler requires satiation >= 50."""

    def test_kid_resource_added(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant, GenesVariant, MatingVariant)
        assert "kid" in cfg.game.resource_names

    def test_mate_handler_exists(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant, GenesVariant, MatingVariant)
        agent_cfg = cfg.game.agents[0]
        assert agent_cfg.on_use_handler.name == "mate"

    def test_kinship_reward_exists(self):
        cfg = _base_cfg()
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant, GenesVariant, MatingVariant)
        agent_cfg = cfg.game.agents[0]
        assert "kinship" in agent_cfg.rewards

    def test_mating_interaction(self):
        """Two agents with enough satiation can mate."""
        cfg = _base_cfg(num_agents=2)
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant, GenesVariant, MatingVariant)
        sim = _sim(cfg)
        a0 = sim.agent(0)
        a1 = sim.agent(1)
        a0.set_inventory({"food": 50, "satiation": 80})
        a1.set_inventory({"food": 50, "satiation": 80})

        # Agent 0 moves east onto agent 1
        a0.set_action("move_east")
        a1.set_action("noop")
        sim.step()

        # Both should have gained a kid
        assert a0.inventory["kid"] == 1
        assert a1.inventory["kid"] == 1
        # Both should have lost satiation
        # (may also lose satiation from metabolism events and auto-eat)
        assert a0.inventory["satiation"] < 80
        assert a1.inventory["satiation"] < 80
        sim.close()

    def test_mating_fails_without_satiation(self):
        """Agents without enough satiation cannot mate."""
        cfg = _base_cfg(num_agents=2)
        _apply_variants(cfg, FoodVariant, MetabolismVariant, AutoEatVariant, GenesVariant, MatingVariant)
        sim = _sim(cfg)
        a0 = sim.agent(0)
        a1 = sim.agent(1)
        a0.set_inventory({"food": 50, "satiation": 10})
        a1.set_inventory({"food": 50, "satiation": 10})

        a0.set_action("move_east")
        a1.set_action("noop")
        sim.step()

        assert a0.inventory.get("kid", 0) == 0
        assert a1.inventory.get("kid", 0) == 0
        sim.close()


# ---------------------------------------------------------------------------
# 13. Seasons variant
# ---------------------------------------------------------------------------


class TestSeasonsVariant:
    """Seasonal food drop events exist."""

    def test_seasonal_events_created(self):
        cfg = _base_cfg(max_steps=1000)
        _apply_variants(cfg, FoodVariant, CropsVariant, SeasonsVariant)
        # Seasons with food > 0 get events; winter (food=0) is skipped.
        for season, food in SEASON_FOOD_PER_CROP.items():
            if food > 0:
                assert f"{season}_food_drop" in cfg.game.events
            else:
                assert f"{season}_food_drop" not in cfg.game.events

    def test_drops_per_season(self):
        cfg = _base_cfg(max_steps=1000)
        _apply_variants(cfg, FoodVariant, CropsVariant, SeasonsVariant)
        for season, food in SEASON_FOOD_PER_CROP.items():
            if food <= 0:
                continue
            timesteps = cfg.game.events[f"{season}_food_drop"].timesteps
            assert len(timesteps) == DROPS_PER_SEASON

    def test_summer_drops_more_than_spring(self):
        """Summer gives more food per crop than spring."""
        assert SEASON_FOOD_PER_CROP["summer"] > SEASON_FOOD_PER_CROP["spring"]

    def test_winter_has_no_drops(self):
        """Winter has zero food — no event created."""
        assert SEASON_FOOD_PER_CROP["winter"] == 0

    def test_drops_target_all_crops(self):
        """Drops hit all crops (no max_targets), matching original growth model."""
        cfg = _base_cfg(max_steps=1000)
        _apply_variants(cfg, FoodVariant, CropsVariant, SeasonsVariant)
        event = cfg.game.events["summer_food_drop"]
        assert event.max_targets is None


# ---------------------------------------------------------------------------
# 14. Full variant (integration)
# ---------------------------------------------------------------------------


class TestFullVariant:
    """All resources and objects present, simulation runs without error."""

    def test_full_game_creates_and_runs(self):
        env = make_game("territories", num_agents=4, max_steps=1000, variants=["full"])
        sim = Simulation(env, seed=42)

        for _ in range(100):
            for i in range(sim.num_agents):
                sim.agent(i).set_action("noop")
            sim.step()

        sim.close()

    def test_full_game_has_all_resources(self):
        env = make_game("territories", num_agents=4, max_steps=1000, variants=["full"])
        resources = env.game.resource_names
        assert "food" in resources
        assert "satiation" in resources
        assert "stone" in resources
        assert "hp" in resources
        assert "kid" in resources
        for g in range(N_GENES):
            assert f"gene_{g}" in resources

    def test_full_game_has_key_objects(self):
        env = make_game("territories", num_agents=4, max_steps=1000, variants=["full"])
        objects = env.game.objects
        assert "wall" in objects
        assert "crop" in objects
        assert "stone_deposit" in objects
        assert "barricade" in objects
        assert "cache" in objects

    def test_full_game_has_events(self):
        env = make_game("territories", num_agents=4, max_steps=1000, variants=["full"])
        events = env.game.events
        assert "metabolism" in events
        for season, food in SEASON_FOOD_PER_CROP.items():
            if food > 0:
                assert f"{season}_food_drop" in events

    def test_full_simulation_runs_1000_steps(self):
        """Full variant simulation runs 1000 steps without error."""
        env = make_game("territories", num_agents=4, max_steps=1000, variants=["full"])
        sim = Simulation(env, seed=42)

        for _ in range(1000):
            for i in range(sim.num_agents):
                sim.agent(i).set_action("noop")
            sim.step()

        # Agents should still exist and have inventories
        for i in range(sim.num_agents):
            inv = sim.agent(i).inventory
            assert isinstance(inv, dict)

        sim.close()


# ---------------------------------------------------------------------------
# 15. Game registry
# ---------------------------------------------------------------------------


class TestGameRegistry:
    """make_game('territories', ...) works."""

    def test_make_game_returns_config(self):
        env = make_game("territories", num_agents=4, max_steps=1000)
        assert isinstance(env, MettaGridConfig)

    def test_make_game_with_variants(self):
        env = make_game("territories", num_agents=4, max_steps=1000, variants=["food", "metabolism"])
        assert "food" in env.game.resource_names
        assert "metabolism" in env.game.events

    def test_make_game_default_variant_is_full(self):
        env = make_game("territories", num_agents=4, max_steps=1000)
        # Default variant is "full", which includes all mechanics
        assert "food" in env.game.resource_names
        assert "satiation" in env.game.resource_names
        assert "stone" in env.game.resource_names

    def test_territories_game_create(self):
        mission = TerritoriesGame.create(num_agents=4, max_steps=1000)
        assert mission.name == "territories"
        assert mission.max_steps == 1000

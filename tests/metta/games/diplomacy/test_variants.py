from metta.games.diplomacy.game import DiplomacyAdjacencyBoard, DiplomacyGame
from metta.games.diplomacy.variants import (
    CompactArenaVariant,
    normalize_variant_names,
    parse_variants,
    resolve_variant_selection,
)
from metta.games.games import make_game
from mettagrid.test_support.mapgen import render_scene


def test_parse_variants_resolves_dependencies() -> None:
    names = [variant.name for variant in parse_variants(["full"])]
    assert "discussion_sessions" in names
    assert "compact" in names
    assert "crisis_surge" in names
    assert "sabotage_heavy" in names
    assert names[-1] == "full"


def test_resolve_variant_selection_resolves_dependencies() -> None:
    names = list(resolve_variant_selection(["full"]).configured_names())
    assert "discussion_sessions" in names
    assert "compact" in names
    assert "crisis_surge" in names
    assert "sabotage_heavy" in names
    assert names[-1] == "full"


def test_normalize_variant_names_dedupes_requested_names_preserving_order() -> None:
    assert normalize_variant_names(["full", "full", "compact", "compact"]) == ["full", "compact"]


def test_diplomacy_game_uses_explicit_variant_module_prefix() -> None:
    assert DiplomacyGame.variant_module_prefixes() == ("metta.games.diplomacy.variants.",)


def test_hidden_variant_request_clears_default_world_layout() -> None:
    mission = DiplomacyGame.create(8, 120).with_variants(["stations"])
    assert mission.default_variant is None


def test_public_variant_request_keeps_default_world_layout() -> None:
    mission = DiplomacyGame.create(8, 120).with_variants(["compact"])
    assert mission.default_variant == "world_layout"


def test_diplomacy_mission_string_variants_use_mission_local_registry() -> None:
    mission = DiplomacyGame.create(8, 120).with_variants(["full"])
    mission.make_env()

    assert mission.has_variant("compact")
    assert mission.has_variant("discussion_sessions")
    assert mission.required_variant(CompactArenaVariant).name == "compact"


def test_make_game_labels_only_explicit_variants() -> None:
    base = make_game("diplomacy", num_agents=8, max_steps=120)
    full = make_game("diplomacy", num_agents=8, max_steps=120, variants=["full"])

    assert base.label == "diplomacy_arena.basic"
    assert full.label == "diplomacy_arena.basic.full"


def test_discussion_variant_skips_windows_that_cannot_end_before_max_steps() -> None:
    env = DiplomacyGame.create(8, 5).with_variants(["discussion_sessions"]).make_env()

    assert "campaign_0_spring_discussion_start" not in env.game.events
    assert "campaign_0_spring_discussion_end" not in env.game.events


def test_diplomacy_board_renders_without_core_stations() -> None:
    scene = render_scene(
        DiplomacyAdjacencyBoard.Config(
            seed=1,
            spawn_count=8,
            include_core_stations=False,
            include_sabotage_station=False,
            placement_variant="world",
        ),
        (60, 60),
    )

    placed_names = set(scene.grid.ravel())
    assert "reactor_station" not in placed_names
    assert "comms_station" not in placed_names
    assert "diplomacy_station" not in placed_names

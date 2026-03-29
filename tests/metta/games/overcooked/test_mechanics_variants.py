from __future__ import annotations

import pytest

from cogames.variants import VariantRegistry
from metta.games.games import make_game
from metta.games.overcooked.game import OvercookedGame, build_ticket_specs
from metta.games.overcooked.variants import (
    build_variant_registry,
    overcooked_mechanics,
    parse_variants,
    resolved_variant_names,
)
from metta.games.overcooked.variants.difficulty import HardVariant, TutorialVariant
from metta.games.overcooked.variants.layout import LayoutLineVariant
from metta.games.overcooked.variants.mechanics import (
    DishwashingVariant,
    FriesBurnVariant,
    FriesRecipeVariant,
    FullMechanicsVariant,
    SaladRecipeVariant,
    SoupBurnVariant,
    SoupRecipeVariant,
)
from metta.games.overcooked.variants.timing import (
    FAST_FRIES_BURN_TICKS,
    FAST_SOUP_BURN_TICKS,
    LONG_FRIES_COOK_TICKS,
    LONG_SOUP_COOK_TICKS,
    SHORT_FRIES_COOK_TICKS,
    SHORT_SOUP_COOK_TICKS,
)


class RecordingVariantAccess:
    def __init__(self) -> None:
        self.required_calls: list[type] = []
        self.optional_calls: list[type] = []

    def required(self, variant_type: type):
        self.required_calls.append(variant_type)
        return variant_type()

    def optional(self, variant_type: type):
        self.optional_calls.append(variant_type)
        return None


def test_parse_full_variant_resolves_mechanics_dependencies() -> None:
    resolved = resolved_variant_names(["full"])
    assert set(resolved) == {
        "reset_mechanics",
        "queue_orders",
        "salad_recipe",
        "soup_recipe",
        "dishwashing",
        "fries_recipe",
        "soup_burn",
        "fries_burn",
        "full",
    }
    assert resolved.index("reset_mechanics") < resolved.index("queue_orders")
    assert resolved.index("soup_recipe") < resolved.index("soup_burn")
    assert resolved.index("fries_recipe") < resolved.index("fries_burn")
    assert resolved.index("full") == len(resolved) - 1


def test_parse_rush_hour_variant_resolves_hard_dependency_first() -> None:
    resolved = resolved_variant_names(["rush_hour"])
    assert resolved[-2:] == ["hard", "rush_hour"]
    assert "full" in resolved
    assert resolved.index("full") < resolved.index("hard")


def test_parse_tutorial_variant_resolves_salad_and_layout_foundation() -> None:
    resolved = resolved_variant_names(["tutorial"])
    assert "salad_recipe" in resolved
    assert "layout_line" in resolved
    assert resolved.index("salad_recipe") < resolved.index("tutorial")
    assert resolved.index("layout_line") < resolved.index("tutorial")


def test_parse_variants_uses_local_variant_types() -> None:
    resolved = parse_variants(["full"])
    assert isinstance(resolved[-1], FullMechanicsVariant)


def test_build_variant_registry_uses_registry_backed_factory() -> None:
    registry = build_variant_registry(["full"])
    assert registry.get("full") is not None
    assert isinstance(registry.get("full"), FullMechanicsVariant)


def test_variants_express_lazy_registry_dependencies_for_daveey_shape() -> None:
    full_access = RecordingVariantAccess()
    FullMechanicsVariant().configure(full_access)
    assert full_access.required_calls == [
        SaladRecipeVariant,
        SoupRecipeVariant,
        DishwashingVariant,
        FriesRecipeVariant,
        SoupBurnVariant,
        FriesBurnVariant,
    ]

    tutorial_access = RecordingVariantAccess()
    TutorialVariant().configure(tutorial_access)
    assert tutorial_access.required_calls == [SaladRecipeVariant, LayoutLineVariant]

    hard_access = RecordingVariantAccess()
    HardVariant().configure(hard_access)
    assert hard_access.required_calls == [FullMechanicsVariant]


def test_parse_variants_rejects_unknown_name() -> None:
    with pytest.raises(ValueError, match="Unknown variant"):
        parse_variants(["does_not_exist"])


def test_parse_variants_dedupes_requested_names_preserving_order() -> None:
    resolved = resolved_variant_names(["rush_hour", "rush_hour", "hard", "hard"])
    assert resolved.count("hard") == 1
    assert resolved.count("rush_hour") == 1
    assert resolved[-2:] == ["hard", "rush_hour"]


def test_overcooked_curriculum_mechanics_exclude_timing_stress_variants() -> None:
    mechanics = overcooked_mechanics()
    assert "short_cook" not in mechanics
    assert "long_cook" not in mechanics
    assert "fast_burn" not in mechanics


def test_dependency_registry_builds_full_overcooked_graph() -> None:
    edges = VariantRegistry([FullMechanicsVariant()]).build_dependency_graph()
    required_edges = {
        ("full", "salad_recipe", "required"),
        ("full", "soup_recipe", "required"),
        ("full", "fries_recipe", "required"),
        ("full", "dishwashing", "required"),
        ("full", "soup_burn", "required"),
        ("full", "fries_burn", "required"),
    }
    assert required_edges.issubset(set(edges))


def test_salad_recipe_variant_scopes_orders_and_serving_to_salad() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["salad_recipe"])

    arrivals = [name for name in env.game.events if name.startswith("ticket_arrival_")]
    assert arrivals
    assert all(name.endswith("_salad") for name in arrivals)
    assert "soup_finish_cook" not in env.game.events
    assert "fries_finish_cook" not in env.game.events

    serving_handlers = env.game.objects["serving_station"].on_use_handlers
    assert serving_handlers
    assert all(name.endswith("_salad") for name in serving_handlers)


def test_queue_orders_variant_keeps_default_ticket_arrivals_even_without_recipe_mechanics() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["queue_orders"])

    arrivals = [name for name in env.game.events if name.startswith("ticket_arrival_")]
    assert len(arrivals) == len(build_ticket_specs(max_steps=120))


def test_soup_recipe_variant_disables_burn_by_default() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["soup_recipe"])
    assert "soup_finish_cook" in env.game.events
    assert "soup_burn" not in env.game.events
    assert "fries_finish_cook" not in env.game.events


def test_soup_burn_variant_enables_burn_events() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["soup_burn"])
    assert "soup_finish_cook" in env.game.events
    assert "soup_burn" in env.game.events


def test_fries_burn_variant_enables_fryer_burn_events() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["fries_burn"])
    assert "fries_finish_cook" in env.game.events
    assert "fries_burn" in env.game.events


def test_short_cook_variant_reduces_cook_timers() -> None:
    mission = OvercookedGame.create(4, 120).with_variants(["short_cook"])
    settings = mission._resolved_settings()
    env = mission.make_env()

    assert mission.required_variant(FullMechanicsVariant).name == "full"
    assert settings.soup_cook_ticks == SHORT_SOUP_COOK_TICKS
    assert settings.fries_cook_ticks == SHORT_FRIES_COOK_TICKS
    assert "soup_finish_cook" in env.game.events
    assert "fries_finish_cook" in env.game.events


def test_long_cook_variant_extends_cook_timers() -> None:
    mission = OvercookedGame.create(4, 120).with_variants(["long_cook"])
    settings = mission._resolved_settings()
    mission.make_env()

    assert mission.required_variant(FullMechanicsVariant).name == "full"
    assert settings.soup_cook_ticks == LONG_SOUP_COOK_TICKS
    assert settings.fries_cook_ticks == LONG_FRIES_COOK_TICKS


def test_fast_burn_variant_tightens_burn_windows() -> None:
    mission = OvercookedGame.create(4, 120).with_variants(["fast_burn"])
    settings = mission._resolved_settings()
    env = mission.make_env()

    assert mission.required_variant(FullMechanicsVariant).name == "full"
    assert settings.soup_burn_ticks == FAST_SOUP_BURN_TICKS
    assert settings.fries_burn_ticks == FAST_FRIES_BURN_TICKS
    assert "soup_burn" in env.game.events
    assert "fries_burn" in env.game.events


def test_overcooked_defaults_to_full_variant_mechanics_surface() -> None:
    default_env = make_game("overcooked", num_agents=8, max_steps=180)
    full_env = make_game("overcooked", num_agents=8, max_steps=180, variants=["full"])

    assert default_env.game.resource_names == full_env.game.resource_names
    assert set(default_env.game.objects) == set(full_env.game.objects)
    assert set(default_env.game.events) == set(full_env.game.events)
    assert default_env.game.actions.actions() == full_env.game.actions.actions()


def test_overcooked_agents_render_as_scrambler_chefs() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120)

    assert "agent" in env.game.render.assets
    assert env.game.render.assets["agent"][0].asset == "scrambler"


def test_overcooked_labels_only_requested_variants_not_registry_dependencies() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["rush_hour"])
    assert env.label.endswith(".rush_hour")
    assert ".hard" not in env.label


def test_overcooked_labels_dedupe_duplicate_requested_variants() -> None:
    env = make_game("overcooked", num_agents=4, max_steps=120, variants=["rush_hour", "rush_hour"])
    assert env.label.endswith(".rush_hour")
    assert env.label.count(".rush_hour") == 1


def test_overcooked_mission_string_variants_use_mission_local_registry() -> None:
    mission = OvercookedGame.create(4, 120).with_variants(["rush_hour"])
    mission.make_env()

    assert mission.has_variant("hard")
    assert mission.required_variant(HardVariant).name == "hard"
    assert mission.required_variant(FullMechanicsVariant).name == "full"


def test_overcooked_hidden_mechanics_request_disables_default_variant() -> None:
    mission = OvercookedGame.create(4, 120).with_variants(["salad_recipe"])
    assert mission.default_variant is None

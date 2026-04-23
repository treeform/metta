from __future__ import annotations

from types import SimpleNamespace

import pytest

from metta.common.tool import tool_path as tool_path_module
from metta.common.tool.recipe_registry import recipe_registry
from metta.common.tool.tool_path import resolve_and_load_tool_maker

pytestmark = pytest.mark.setup


def test_short_cogsguard_recipe_resolves_to_canonical_namespace() -> None:
    recipe_registry.clear()
    try:
        recipe = recipe_registry.get("cogsguard")
        assert recipe is not None
        assert recipe.module_name == "recipes.game.cogsguard"
        assert recipe.short_name == "cogsguard"
    finally:
        recipe_registry.clear()


def test_short_cogsguard_recipe_resolves_without_full_discovery(monkeypatch: pytest.MonkeyPatch) -> None:
    recipe_registry.clear()
    try:
        monkeypatch.setattr(
            recipe_registry,
            "_ensure_discovered",
            lambda: (_ for _ in ()).throw(AssertionError("full recipe discovery should not run")),
        )
        recipe = recipe_registry.get("cogsguard")
        assert recipe is not None
        assert recipe.module_name == "recipes.game.cogsguard"
    finally:
        recipe_registry.clear()


def test_short_cogsguard_train_tool_path_prefers_canonical_namespace() -> None:
    recipe_registry.clear()
    try:
        maker = resolve_and_load_tool_maker("cogsguard.train")
        assert maker is not None
        assert maker.__module__ == "recipes.game.cogsguard"
        assert maker.__name__ == "train"
    finally:
        recipe_registry.clear()


def test_short_tribal_village_play_tool_path_prefers_canonical_namespace() -> None:
    recipe_registry.clear()
    try:
        maker = resolve_and_load_tool_maker("tribal_village.play")
        assert maker is not None
        assert maker.__module__ == "recipes.game.tribal_village"
        assert maker.__name__ == "play"
    finally:
        recipe_registry.clear()


def test_hyphenated_tribal_village_short_name_resolves_to_canonical_namespace() -> None:
    recipe_registry.clear()
    try:
        recipe = recipe_registry.get("tribal-village")
        assert recipe is not None
        assert recipe.module_name == "recipes.game.tribal_village"
    finally:
        recipe_registry.clear()


def test_hyphenated_tribal_village_play_tool_path_prefers_canonical_namespace() -> None:
    recipe_registry.clear()
    try:
        maker = resolve_and_load_tool_maker("tribal-village.play")
        assert maker is not None
        assert maker.__module__ == "recipes.game.tribal_village"
        assert maker.__name__ == "play"
    finally:
        recipe_registry.clear()


def test_short_overcogged_play_tool_path_prefers_canonical_namespace_over_package_export(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    recipe_registry.clear()
    try:
        monkeypatch.setattr(
            tool_path_module,
            "importlib",
            SimpleNamespace(
                import_module=lambda name: SimpleNamespace(play=lambda: "direct-package-play")
                if name == "overcogged"
                else None
            ),
        )
        maker = resolve_and_load_tool_maker("overcogged.play")
        assert maker is not None
        assert maker.__module__ == "recipes.game.overcogged"
        assert maker.__name__ == "play"
    finally:
        recipe_registry.clear()


def test_short_name_recipe_lookup_prefers_game_then_prod_then_experiment() -> None:
    game_recipe = object()
    prod_recipe = object()
    experiment_recipe = object()

    recipe_registry.clear()
    try:
        recipe_registry.path_to_recipe = {
            "recipes.game.foo": game_recipe,
            "recipes.prod.foo": prod_recipe,
            "recipes.experiment.foo": experiment_recipe,
        }
        recipe_registry._discovered = True

        for key_to_remove, expected_recipe in (
            ("recipes.game.foo", game_recipe),
            ("recipes.prod.foo", prod_recipe),
            ("recipes.experiment.foo", experiment_recipe),
        ):
            assert recipe_registry.get("foo") is expected_recipe
            recipe_registry.path_to_recipe.pop(key_to_remove, None)
    finally:
        recipe_registry.clear()

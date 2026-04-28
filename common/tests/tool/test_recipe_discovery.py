"""Tests for recipe discovery without __init__.py files."""

import pytest

from metta.common.tool.recipe import Recipe
from metta.common.tool.recipe_registry import recipe_registry


@pytest.fixture(scope="module")
def discovered_recipes() -> list[Recipe]:
    recipe_registry.clear()
    recipe_registry.discover_all()
    return recipe_registry.get_all()


def test_recipe_discovery_without_init(discovered_recipes: list[Recipe]) -> None:
    """Test that recipes are discovered even in subdirectories without __init__.py."""
    recipes = {r.module_name for r in discovered_recipes}

    # Should find recipes in subdirectories without __init__.py
    # Should find top-level recipes
    assert "recipes.experiment.episode_runner" in recipes, f"Should find top-level recipes. Found: {sorted(recipes)}"

    # Should skip __init__.py files
    assert "recipes.experiment.__init__" not in recipes, "Should skip __init__.py files"

    # Should skip private modules
    assert not any(name.split(".")[-1].startswith("_") for name in recipes), (
        f"Should skip private modules. Found: {sorted(recipes)}"
    )


def test_recipe_registry_get_normalizes_paths(discovered_recipes: list[Recipe]) -> None:
    """Test that RecipeRegistry.get() handles both short and full paths."""
    assert discovered_recipes

    # Should work with full path
    recipe_full = recipe_registry.get("recipes.experiment.episode_runner")
    assert recipe_full is not None, "Should find recipe with full path"

    # Should work with short path
    recipe_short = recipe_registry.get("episode_runner")
    assert recipe_short is not None, "Should find recipe with short path"

    # Should be the same recipe
    assert recipe_full.module_name == recipe_short.module_name


def test_recipe_short_name(discovered_recipes: list[Recipe]) -> None:
    """Test Recipe.short_name property."""
    assert discovered_recipes

    recipe = recipe_registry.get("episode_runner")
    assert recipe is not None

    assert recipe.module_name == "recipes.experiment.episode_runner"
    assert recipe.short_name == "episode_runner"

"""Full variant: recipes and burn combined."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.overcogged.variants.burn import BurnVariant
from metta.games.overcogged.variants.recipes import RecipesVariant


class FullVariant(CoGameMissionVariant):
    """All core mechanics: recipes and burn."""

    name: str = "full"
    description: str = "Recipes and burn mechanics combined."

    def dependencies(self) -> Deps:
        return Deps(required=[RecipesVariant, BurnVariant])

"""Full variant: all core territories mechanics combined."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.auto_eat import AutoEatVariant
from metta.games.territories.variants.barricade import BarricadeVariant
from metta.games.territories.variants.hp import HpVariant
from metta.games.territories.variants.mating import MatingVariant
from metta.games.territories.variants.metabolism import MetabolismVariant
from metta.games.territories.variants.multi_year import MultiYear5Variant
from metta.games.territories.variants.seasons import SeasonsVariant
from metta.games.territories.variants.storage import StorageVariant


class FullVariant(CoGameMissionVariant):
    """All mechanics: metabolism, auto-eat, seasons, HP, combat, building, storage, mating."""

    name: str = "full"
    description: str = "All territories mechanics."

    def dependencies(self) -> Deps:
        return Deps(
            required=[
                MetabolismVariant,
                AutoEatVariant,
                MultiYear5Variant,
                SeasonsVariant,
                HpVariant,
                BarricadeVariant,
                StorageVariant,
                MatingVariant,
            ]
        )

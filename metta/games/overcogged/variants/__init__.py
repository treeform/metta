"""Overcogged game variants."""

from metta.games.overcogged.variants.burn import BurnVariant
from metta.games.overcogged.variants.cramped_kitchen import CrampedKitchenVariant
from metta.games.overcogged.variants.fast_burn import FastBurnVariant
from metta.games.overcogged.variants.full import FullVariant
from metta.games.overcogged.variants.long_cook import LongCookVariant
from metta.games.overcogged.variants.recipes import RecipesVariant
from metta.games.overcogged.variants.short_cook import ShortCookVariant
from metta.games.overcogged.variants.tips import TipsVariant

VARIANTS = [
    RecipesVariant(),
    TipsVariant(),
    BurnVariant(),
    ShortCookVariant(),
    LongCookVariant(),
    FastBurnVariant(),
    CrampedKitchenVariant(),
    FullVariant(),
]

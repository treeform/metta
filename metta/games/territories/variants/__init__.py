"""Territories game variants."""

from metta.games.territories.variants.auto_eat import AutoEatVariant
from metta.games.territories.variants.barricade import BarricadeVariant
from metta.games.territories.variants.building import BuildingVariant
from metta.games.territories.variants.combat import CombatVariant
from metta.games.territories.variants.crops import CropsVariant
from metta.games.territories.variants.food import FoodVariant
from metta.games.territories.variants.full import FullVariant
from metta.games.territories.variants.genes import GenesVariant
from metta.games.territories.variants.hp import HpVariant
from metta.games.territories.variants.mating import MatingVariant
from metta.games.territories.variants.metabolism import MetabolismVariant
from metta.games.territories.variants.multi_year import MultiYear5Variant, MultiYear10Variant
from metta.games.territories.variants.reproduction import ReproductionVariant
from metta.games.territories.variants.seasons import SeasonsVariant
from metta.games.territories.variants.stone import StoneVariant
from metta.games.territories.variants.storage import StorageVariant

VARIANTS = [
    AutoEatVariant(),
    BarricadeVariant(),
    BuildingVariant(),
    CombatVariant(),
    CropsVariant(),
    FoodVariant(),
    FullVariant(),
    GenesVariant(),
    HpVariant(),
    MatingVariant(),
    MetabolismVariant(),
    MultiYear5Variant(),
    MultiYear10Variant(),
    ReproductionVariant(),
    SeasonsVariant(),
    StoneVariant(),
    StorageVariant(),
]

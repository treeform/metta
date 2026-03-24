"""Combat variant: vibe-based attack system.

Agents switch to 'swords' vibe to enter attack mode. Moving into another
agent while in swords mode triggers an attack.  Stone acts as both weapon
power (attacker) and armor (defender).  Successful attacks steal food and
steal loot from the target.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.food import FoodVariant
from metta.games.territories.variants.stone import StoneVariant
from mettagrid.config.action_config import AttackActionConfig, AttackOutcome, ChangeVibeActionConfig
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.config.vibes import Vibe

DEFENSE_FOOD_COST = 5
FREEZE_DURATION = 20

# Only expose two vibes: default (peaceful) and swords (attack mode).
COMBAT_VIBES = [
    Vibe("😐", "default", category="emotion"),
    Vibe("⚔️", "swords"),
]


class CombatVariant(CoGameMissionVariant):
    """Enable vibe-based attack. Swords vibe triggers attack on move-into-agent."""

    name: str = "combat"
    description: str = "Switch to swords vibe to attack. Stone = weapon + armor. Steal food on hit."

    def dependencies(self) -> Deps:
        return Deps(required=[FoodVariant, StoneVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.actions.attack = AttackActionConfig(
            enabled=True,
            vibes=["swords"],
            defense_resources={"food": DEFENSE_FOOD_COST},
            weapon_resources={"stone": 1},
            armor_resources={"stone": 1},
            success=AttackOutcome(
                loot=["food"],
            ),
        )

        env.game.actions.change_vibe = ChangeVibeActionConfig(
            vibes=COMBAT_VIBES,
        )

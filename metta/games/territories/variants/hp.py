"""HP variant: agents have hit points. Attacks reduce HP; death at HP=0.

Original: HP starts at 1, increases to MAX_HP=3 at reproduction age.
Attack reduces HP by 1. Death at HP=0 loots food, stone, satiation.

In MettaGrid, we use HP as the attack defense resource. Each attack
costs the defender 1 HP. When HP runs out, the next attack succeeds
and loots everything.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.combat import CombatVariant
from mettagrid.config.action_config import AttackActionConfig, AttackOutcome
from mettagrid.config.mettagrid_config import MettaGridConfig, ResourceLimitsConfig
from mettagrid.config.render_config import RenderHudConfig, RenderStatusBarConfig

MAX_HP = 3


class HpVariant(CoGameMissionVariant):
    """Add HP resource. Attacks cost 1 HP to defend; HP=0 means loot on next hit."""

    name: str = "hp"
    description: str = "Agents have 3 HP. Each attack costs 1 HP to block. HP=0 = loot on hit."

    def dependencies(self) -> Deps:
        return Deps(required=[CombatVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.resource_names = list(env.game.resource_names) + ["hp"]

        for agent in env.game.agents:
            agent.inventory.limits["hp"] = ResourceLimitsConfig(base=MAX_HP, resources=["hp"])
            agent.inventory.initial["hp"] = MAX_HP

        # Override attack config: HP is the defense resource instead of food.
        # Stone still acts as weapon/armor modifier.
        attack = env.game.actions.attack
        env.game.actions.attack = AttackActionConfig(
            enabled=True,
            vibes=attack.vibes,
            defense_resources={"hp": 1},
            weapon_resources={"stone": 1},
            armor_resources={"stone": 1},
            success=AttackOutcome(
                loot=["food", "stone", "satiation"],
            ),
        )

        env.game.render.agent_huds["hp"] = RenderHudConfig(resource="hp", max=MAX_HP, rank=4)
        env.game.render.object_status["agent"]["hp"] = RenderStatusBarConfig(
            resource="hp",
            short_name="HP",
            max=MAX_HP,
            rank=4,
        )

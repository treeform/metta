"""Mating variant: on-use interaction produces kids. Reward via kinship.

When agent A walks into agent B, both get +1 kid (if both have food).
The kid reward is weighted by kinship: sum of kids across agents sharing
each gene tag, normalized by N_GENES.
"""

from __future__ import annotations

from cogames.core import CoGameMissionVariant, Deps
from metta.games.territories.variants.food import FoodVariant
from metta.games.territories.variants.genes import N_GENES, GenesVariant
from mettagrid.config.filter.tag_filter import hasTag
from mettagrid.config.game_value import QueryInventoryValue, SumGameValue
from mettagrid.config.handler_config import Handler, actorHas, allOf, targetHas, updateActor, updateTarget
from mettagrid.config.mettagrid_config import MettaGridConfig, ResourceLimitsConfig
from mettagrid.config.query import query
from mettagrid.config.render_config import RenderHudConfig, RenderStatusBarConfig
from mettagrid.config.reward_config import reward
from mettagrid.config.tag import typeTag

# Original: both parents lose MAX_SATIATION/2 = 50 satiation.
MATE_SATIATION_COST = 50


class MatingVariant(CoGameMissionVariant):
    """Mating on contact: both agents get +1 kid. Reward weighted by kinship."""

    name: str = "mating"
    description: str = "Walk into another agent to mate (+1 kid each). Reward = kids across kin."

    def dependencies(self) -> Deps:
        return Deps(required=[FoodVariant, GenesVariant])

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        if "kid" not in env.game.resource_names:
            env.game.resource_names = list(env.game.resource_names) + ["kid"]

        max_steps = env.game.max_steps

        for agent in env.game.agents:
            inv = agent.inventory
            inv.limits["kid"] = ResourceLimitsConfig(base=100, resources=["kid"])

            # Mating handler: both agents must have satiation > 50, costs 50 satiation each.
            mate_handler = Handler(
                name="mate",
                filters=[
                    actorHas({"satiation": MATE_SATIATION_COST}),
                    targetHas({"satiation": MATE_SATIATION_COST}),
                ],
                mutations=[
                    updateActor({"kid": 1, "satiation": -MATE_SATIATION_COST}),
                    updateTarget({"kid": 1, "satiation": -MATE_SATIATION_COST}),
                ],
            )
            agent.on_use_handler = allOf([agent.on_use_handler, mate_handler])

            # Kinship reward: sum kids across agents sharing each gene tag.
            gene_kid_sums = []
            for g in range(N_GENES):
                allele = inv.initial.get(f"gene_{g}", 0)
                tag = f"gene_{g}:{allele}"
                gene_kid_sums.append(
                    QueryInventoryValue(
                        query=query(typeTag("agent"), [hasTag(tag)]),
                        item="kid",
                    )
                )

            agent.rewards["kinship"] = reward(
                SumGameValue(values=gene_kid_sums),
                weight=1.0 / N_GENES / max_steps,
            )

        env.game.render.agent_huds["kid"] = RenderHudConfig(resource="kid", max=10, rank=3)
        env.game.render.object_status["agent"]["kid"] = RenderStatusBarConfig(
            resource="kid",
            short_name="KD",
            max=10,
            divisions=10,
            rank=3,
        )

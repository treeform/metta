"""Burn variant: cooked dishes burn if left in hub too long."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant
from mettagrid.config.event_config import EventConfig, periodic
from mettagrid.config.filter import (
    actorHasAnyOf,
    isNot,
    query,
    targetHas,
)
from mettagrid.config.handler_config import Handler
from mettagrid.config.mettagrid_config import MettaGridConfig, ResourceLimitsConfig
from mettagrid.config.mutation import updateTarget
from mettagrid.config.tag import typeTag

BURN_TIME = 40


class BurnVariant(CoGameMissionVariant):
    """Cooked dishes burn if left in hub too long. Burned dishes must be cleared."""

    name: str = "burn"
    description: str = "Adds burn mechanic: cooked dishes left in hub too long become burned (decoder)."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        env.game.resource_names = list(env.game.resource_names) + ["laser", "decoder"]

        # Find all hub objects (base "hub" or per-hub "hub_0", "hub_1", ...).
        hub_names = [n for n in env.game.objects if n == "hub" or n.startswith("hub_")]

        # Gather all carry resources the agent might hold.
        carry_resources = list(env.game.agents[0].inventory.limits["carry"].resources)

        for hub_name in hub_names:
            hub = env.game.objects[hub_name]

            # Add burn resources to hub inventory.
            hub.inventory.limits["burn"] = ResourceLimitsConfig(
                base=65535,
                max=65535,
                resources=["laser"],
            )
            hub.inventory.limits["burned"] = ResourceLimitsConfig(
                base=1,
                max=1,
                resources=["decoder"],
            )

            # Insert clear_burned handler BEFORE deposit handlers.
            old_handlers = dict(hub.on_use_handlers)
            new_handlers: dict[str, Handler] = {}
            inserted = False
            for key, handler in old_handlers.items():
                if key.startswith("deposit_") and not inserted:
                    new_handlers["clear_burned"] = Handler(
                        filters=[
                            isNot(actorHasAnyOf(carry_resources)),
                            targetHas({"decoder": 1}),
                        ],
                        mutations=[updateTarget({"decoder": -1})],
                    )
                    inserted = True
                new_handlers[key] = handler
            if not inserted:
                new_handlers["clear_burned"] = Handler(
                    filters=[
                        isNot(actorHasAnyOf(carry_resources)),
                        targetHas({"decoder": 1}),
                    ],
                    mutations=[updateTarget({"decoder": -1})],
                )
            hub.on_use_handlers = new_handlers

        # Block cooking when hub is burned (typeTag("hub") matches all hubs).
        cook_tick = env.game.events["cook_tick"]
        cook_tick.filters = list(cook_tick.filters) + [isNot(targetHas({"decoder": 1}))]

        # burn_tick: increment laser while cooked dish sits in hub.
        env.game.events["burn_tick"] = EventConfig(
            name="burn_tick",
            target_query=query(typeTag("hub")),
            timesteps=periodic(start=0, period=1),
            filters=[targetHas({"heart": 1})],
            mutations=[updateTarget({"laser": 1})],
            max_targets=None,
        )

        # burn_complete: when laser reaches threshold, convert dish to burned.
        env.game.events["burn_complete"] = EventConfig(
            name="burn_complete",
            target_query=query(typeTag("hub")),
            timesteps=periodic(start=0, period=1),
            filters=[targetHas({"laser": BURN_TIME})],
            mutations=[
                updateTarget({"heart": -1, "laser": -BURN_TIME, "decoder": 1}),
            ],
            max_targets=None,
        )

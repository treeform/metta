"""Short cook variant: halve the cook time."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant
from metta.games.overcogged.game import COOK_TIME
from mettagrid.config.mettagrid_config import MettaGridConfig

SHORT_COOK_TIME = COOK_TIME // 2


class ShortCookVariant(CoGameMissionVariant):
    """Halve the cook time threshold."""

    name: str = "short_cook"
    description: str = f"Cook time reduced to {SHORT_COOK_TIME} (half of default {COOK_TIME})."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        # Update all hub objects (base "hub" or per-hub "hub_0", "hub_1", ...).
        for obj_name, obj in env.game.objects.items():
            if obj_name == "hub" or obj_name.startswith("hub_"):
                obj.inventory.initial["energy"] = SHORT_COOK_TIME

        # Update all cook_complete events to reset energy to shorter value.
        for event_name, event in env.game.events.items():
            if event_name.startswith("cook_complete"):
                for mut in event.mutations:
                    if hasattr(mut, "deltas") and "energy" in mut.deltas:
                        mut.deltas["energy"] = SHORT_COOK_TIME

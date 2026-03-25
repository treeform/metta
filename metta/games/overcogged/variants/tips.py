"""Tips variant: bonus reward for fast delivery."""

from __future__ import annotations

from cogames.core import CoGameMissionVariant
from mettagrid.config.game_value import stat as game_stat
from mettagrid.config.mettagrid_config import MettaGridConfig
from mettagrid.config.reward_config import reward

TIP_WEIGHT = 0.5


class TipsVariant(CoGameMissionVariant):
    """Bonus reward for delivery throughput."""

    name: str = "tips"
    description: str = "Bonus reward weighted by delivery speed."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        # The delivery stat is already tracked. Add a second reward channel
        # that gives extra weight per delivery, incentivizing faster throughput.
        for agent in env.game.agents:
            agent.rewards["tips"] = reward(
                game_stat("delivery", delta=True),
                weight=TIP_WEIGHT,
            )

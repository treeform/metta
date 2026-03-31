"""Game configuration for the Territories game.

Port of jpiabrantes/territories: agents harvest crops, mine stone, fight
over territory, and reproduce.  Territory emerges from defending crop and
stone clusters rather than from explicit wall-building.
"""

from __future__ import annotations

from typing import cast

from pydantic import Field

from cogames.core import CoGameMission
from metta.games.games import register
from metta.games.territories.map import territories_map
from mettagrid.config.action_config import ActionsConfig, MoveActionConfig, NoopActionConfig
from mettagrid.config.mettagrid_config import (
    AgentConfig,
    GameConfig,
    InventoryConfig,
    MettaGridConfig,
    ResourceLimitsConfig,
    WallConfig,
)
from mettagrid.config.obs_config import GlobalObsConfig, ObsConfig
from mettagrid.config.render_config import RenderConfig


class TerritoriesGame(CoGameMission):
    default_variant: str = "full"
    max_steps: int = Field(default=1000)  # 1 year

    @classmethod
    def create(cls, num_agents: int, max_steps: int) -> TerritoriesGame:
        return cls(
            name="territories",
            description="Harvest, mine, fight, reproduce. Territory through force.",
            map_builder=territories_map(num_agents),
            num_cogs=num_agents,
            min_cogs=1,
            max_cogs=num_agents,
            max_steps=max_steps,
        )

    def make_base_env(self) -> MettaGridConfig:
        num_cogs = cast(int, self.num_cogs)
        game = GameConfig(
            map_builder=self.map_builder,
            max_steps=self.max_steps,
            num_agents=num_cogs,
            resource_names=[],
            obs=ObsConfig(
                global_obs=GlobalObsConfig(
                    local_position=True,
                    last_action_move=True,
                ),
            ),
            actions=ActionsConfig(
                move=MoveActionConfig(),
                noop=NoopActionConfig(),
            ),
            agents=[
                AgentConfig(
                    inventory=InventoryConfig(
                        limits={
                            "gear": ResourceLimitsConfig(base=1, max=1, resources=[]),
                        },
                    ),
                    rewards={},
                )
                for _ in range(num_cogs)
            ],
            objects={
                "wall": WallConfig(name="wall"),
            },
            render=RenderConfig(
                assets={
                    "agent": [],
                },
                object_status={"agent": {}},
            ),
        )
        return MettaGridConfig(game=game)


register(
    "territories",
    TerritoriesGame,
    policy_uri="metta://policy/territories_agent",
    policy_packages=["metta.games.territories.agent.territories_agent"],
)

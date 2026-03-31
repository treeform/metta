"""Genes variant: N binary gene resources with per-agent random values.

Each agent gets gene_0..gene_{N-1} set randomly to 0 or 1.
Per-gene tags (gene_0:0, gene_0:1, etc.) enable query-based grouping
for kinship reward sharing.
"""

from __future__ import annotations

import random

from cogames.core import CoGameMissionVariant
from mettagrid.config.mettagrid_config import MettaGridConfig, ResourceLimitsConfig

N_GENES = 3
N_ALLELES = 2  # binary: 0 or 1


class GenesVariant(CoGameMissionVariant):
    """Add N binary gene resources with random per-agent values and gene tags."""

    name: str = "genes"
    description: str = f"{N_GENES} binary gene resources with random per-agent alleles."

    def modify_env(self, mission, env: MettaGridConfig) -> None:
        gene_names = [f"gene_{g}" for g in range(N_GENES)]
        env.game.resource_names = list(env.game.resource_names) + gene_names

        # Declare all gene tags in the game config.
        for g in range(N_GENES):
            for allele in range(N_ALLELES):
                tag = f"gene_{g}:{allele}"
                if tag not in env.game.tags:
                    env.game.tags.append(tag)

        for i, agent in enumerate(env.game.agents):
            # Each agent gets a unique team_id since gene tags differ per agent.
            agent.team_id = i
            genes = [random.randint(0, N_ALLELES - 1) for _ in range(N_GENES)]
            for g, allele in enumerate(genes):
                name = f"gene_{g}"
                agent.inventory.limits[name] = ResourceLimitsConfig(base=1, max=1, resources=[name])
                agent.inventory.initial[name] = allele
                agent.tags.append(f"gene_{g}:{allele}")

"""Metta registry integration for the packaged Overcogged game."""

from __future__ import annotations

from cogames.games.overcogged.game.game import OvercookedGame
from cogames.games.overcogged.variants import parse_variants
from metta.games.games import register

register(
    "overcogged",
    OvercookedGame,
    parse_variants=parse_variants,
    policy_uri="metta://policy/overcogged_agent",
    policy_packages=["metta.games.overcogged.agent.overcogged_agent"],
)

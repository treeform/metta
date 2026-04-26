"""Canonical Werecog recipe bridge."""

from __future__ import annotations

from collections.abc import Sequence
from importlib import import_module

import metta.tools as tools

OPTIONAL_EXTRA = "werecog"


def play(
    policy_uri: str | None = None,
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | str | None = None,
    autostart: bool = True,
) -> tools.PlayTool:
    play_werecog = import_module("werecog.recipe").play
    return play_werecog(
        policy_uri=policy_uri,
        num_agents=num_agents,
        cogs=cogs,
        max_steps=max_steps,
        variants=variants,
        autostart=autostart,
    )

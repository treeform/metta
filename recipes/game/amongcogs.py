"""Canonical AmongCogs recipe bridge."""

from __future__ import annotations

from collections.abc import Sequence
from importlib import import_module

import metta.tools as tools

OPTIONAL_EXTRA = "amongcogs"


def play(
    policy_uri: str | None = None,
    num_agents: int | None = None,
    cogs: int | None = None,
    max_steps: int | None = None,
    variants: Sequence[str] | str | None = None,
    autostart: bool = True,
) -> tools.PlayTool:
    amongcogs_play = import_module("amongcogs.recipe").play
    return amongcogs_play(
        policy_uri=policy_uri,
        num_agents=num_agents,
        cogs=cogs,
        max_steps=max_steps,
        variants=variants,
        autostart=autostart,
    )
